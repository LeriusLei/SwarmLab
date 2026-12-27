"""Bounded projection for the portable viewer. The source of truth stays in the archive."""

import hashlib
import json
from math import ceil
from pathlib import Path
import shutil
import tempfile
from zipfile import BadZipFile, ZipFile
import zlib

from .lab import archive, read_plan, digest
from .jobshop import benchmarks, require

COLUMNS = [
    "id",
    "wave",
    "options",
    "greedy",
    "prob",
    "worker",
    "ready",
    "chosen",
    "sent",
    "start",
    "end",
    "commit",
    "cpu",
]


def projection(run, nodes, detail, workers):
    # Capacity accounting in process-nanoseconds. The four buckets partition
    # the entire interval even if one process executes several jobs in a wave.
    prior = before = within = after = 0
    span = {}
    cpu_zeros = 0
    cost = busy = 0
    best = None
    waits = []
    curve = []
    rows = []
    for number, wave in enumerate(run["waves"]):
        first = min(x["start"] for x in wave["rows"])
        last = max(x["end"] for x in wave["rows"])
        before += (first - prior) * workers
        after += (wave["commit"] - last) * workers
        within += (last - first) * workers
        prior = wave["commit"]
        old = best
        for row in wave["rows"]:
            i = row["id"]
            cost += nodes[i]["work"]
            obj, seq = row["solution"]
            best = obj if best is None else min(best, obj)
            waits.append(wave["chosen"] - row["ready"])
            service = row["end"] - row["start"]
            busy += service
            within -= service
            span[i] = service + max((span[p] for p in nodes[i]["parents"]), default=0)
            cpu_zeros += int(row["cpu"] == 0)
            if detail:
                # Field order is included once. All times remain integral nanoseconds.
                rows.append(
                    [
                        i,
                        number,
                        row["options"],
                        row["greedy"],
                        row["prob"],
                        row["worker"],
                        row["ready"],
                        wave["chosen"],
                        row["sent"],
                        row["start"],
                        row["end"],
                        wave["commit"],
                        row["cpu"],
                    ]
                )
        if old != best:
            curve.append([cost, best])
    wall = run["waves"][-1]["commit"]
    return dict(
        curve=curve,
        cost=cost,
        wall=wall,
        busy=busy,
        span=max(span.values()),
        bound=max(max(span.values()), (busy + workers - 1) // workers),
        idle=[before, within, after],
        cpu_zeros=cpu_zeros,
        wait95=sorted(waits)[ceil(len(waits) * 0.95) - 1],
        rows=rows,
    )


def project_bundle(path, *, expected=None, archive_sha=None, study_id=None):
    """Use one private copy for verification and projection. Only read study data."""
    from . import evidence, protocol

    with tempfile.TemporaryDirectory(prefix="swarmlab-view-") as tmp:
        temp = Path(tmp)
        frozen = temp / "source.zip"
        require(path.is_file() and not path.is_symlink(), "unsafe_bundle")
        # The outer ZIP only wraps the bounded evidence ZIP and two small JSON files.
        limit = evidence.MAX_ARCHIVE + 10 * 1024**2
        require(path.stat().st_size <= limit, "oversize")
        with path.open("rb") as src, frozen.open("xb") as dst:
            while chunk := src.read(65536):
                limit -= len(chunk)
                require(limit >= 0, "oversize")
                dst.write(chunk)
        checksum = evidence.path_digest(frozen)
        require(archive_sha is None or checksum == archive_sha, "changed_bundle")
        try:
            result = protocol.verify_bundle(frozen, expected)
            with ZipFile(frozen) as outer:
                doc = json.loads(outer.read("protocol.json"))
                with outer.open("evidence.zip") as src, (temp / "inner.zip").open("xb") as dst:
                    shutil.copyfileobj(src, dst)
            study = temp / "study"
            study.mkdir()
            with ZipFile(temp / "inner.zip") as inner:
                for name in inner.namelist():
                    if evidence.STUDY_FILE.fullmatch(name):
                        with inner.open(name) as src, (temp / name).open("xb") as dst:
                            shutil.copyfileobj(src, dst)
            view = project(study)
        except (
            BadZipFile,
            zlib.error,
            EOFError,
            KeyError,
            IndexError,
            TypeError,
            AttributeError,
            RuntimeError,
            OverflowError,
            StopIteration,
        ) as err:
            raise ValueError("invalid_frozen_archive") from err
        require(view["digest"] == digest(doc["plan"]), "view_plan_mismatch")
        require(len(view["pairs"]) == result["planned"], "view_pair_mismatch")
        view.update(
            protocol=result["protocol"],
            primary_pct=doc["primary_pct"],
            archive_sha256=checksum,
            study_id=study_id,
        )
        return view


def project(root):
    plan = read_plan(root)
    cases = benchmarks()
    pairs = []
    links = work = 0
    for pair in archive(root):
        nodes = pair["graph"]
        links += sum(len(x["parents"]) for x in nodes) * 2
        work += sum(x["work"] for x in nodes) * 2
        detail = (len(pairs) + 1) * len(nodes) <= 32768
        views = {r["policy"]: projection(r, nodes, detail, plan["workers"]) for r in pair["runs"]}
        # Identical witnesses by ID across policies have already been checked.
        agents = []
        if detail:
            results = {
                row["id"]: row["solution"] for w in pair["runs"][0]["waves"] for row in w["rows"]
            }
            agents = [[x["parents"], x["work"], x["tail"], *results[x["id"]]] for x in nodes]
        pairs.append(
            dict(
                case=pair["case"],
                seed=pair["seed"],
                first=pair["runs"][0]["policy"],
                agents=agents,
                **views,
            )
        )
    return dict(
        agents=plan["agents"],
        workers=plan["workers"],
        explore=plan["explore"],
        layers=plan["layers"],
        digest=digest(plan),
        pairs=pairs,
        columns=COLUMNS,
        work=work,
        links=links,
        cases={k: cases[k] for k in plan["cases"]},
        incomplete=len(list(root.glob("*.start"))) - len(pairs),
    )
