"""Freeze paired designs before collection and bind the analysis to its evidence."""

import argparse
import csv
import hashlib
import io
import os
import shutil
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile, ZipInfo
from . import evidence, lab
from .compare import compare
from .jobshop import require


def design(plan, primary_pct, target_gap):
    require(
        type(primary_pct) is int
        and 1 <= primary_pct <= 100
        and type(target_gap) is int
        and 0 <= target_gap <= 10000,
        "bad_endpoint",
    )
    analysis = evidence.configuration(sorted({primary_pct, 100}), [100, 500, 1000], target_gap)
    return dict(
        schema="marow.protocol.1",
        plan=plan,
        primary_pct=primary_pct,
        analysis=analysis,
        order=list(lab.blocks(plan)),
        estimand="Equal-weight mean 100*(tail-fifo)/optimum in percentage points at primary_pct of total evaluations. Negative favors tail.",
        missing="Only jointly observed pairs contribute. Count every missing side. No imputation. Report null if empty.",
        interruption="Resume missing pairs in original order. Retain abandoned starts. Reject partial analysis.",
        secondary="100% and wall deadlines in ms are descriptive only. No population inference.",
        sources={
            p.name: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for p in [Path(__file__), *evidence.source_files().values()]
        },
    )


def freeze(
    root, *, cases, seeds, agents, workers, layers=4, explore=10, primary_pct=25, target_gap=20
):
    plan = lab.metadata(cases, seeds, agents, workers, layers, explore)
    doc = design(plan, primary_pct, target_gap)
    root.mkdir(parents=True, exist_ok=False)
    lab.publish(root / "protocol.json", lab.pack(doc))
    lab.publish(root / "SHA256", lab.digest(doc).encode())
    study = root / "study"
    study.mkdir()
    lab.publish(study / "plan.json", lab.pack(dict(plan=plan, sha256=lab.digest(plan))))
    return lab.digest(doc)


def check(raw, plan, expected):
    d = json.loads(raw)
    doc = design(plan, d["primary_pct"], d["analysis"]["target_gap"])
    require(lab.pack(doc) == raw and lab.digest(doc) == expected, "protocol_mismatch")
    return doc


def read(root, expected=None, resume=False):
    sha = (root / "SHA256").read_text("ascii")
    require(expected is None or expected == sha, "external_digest_mismatch")
    return check((root / "protocol.json").read_bytes(), lab.read_plan(root / "study", resume), sha)


def run(root, expected):
    doc = read(root, expected, True)
    lock = root / "running.lock"
    with lock.open("x") as f:
        f.write(str(os.getpid()))
    try:
        lab.collect(root / "study", doc["plan"], resume=True)
        read(root, expected)
    finally:
        lock.unlink()


def summary(doc, rows):
    rows = [
        r for r in rows if r["mode"] == "evaluations_pct" and int(r["cap"]) == doc["primary_pct"]
    ]
    require(
        [(r["case"], int(r["seed"]), r["first"]) for r in rows]
        == [(c, s, o[0]) for c, s, o in doc["order"]],
        "missing_or_reordered_pairs",
    )
    pairs = []
    for r in rows:
        a, b = [
            int(r[k + "_objective"]) if r[k + "_objective"] not in ("", None) else None
            for k in lab.POLICIES
        ]
        opt = int(r["optimum"])
        pairs.append(
            dict(
                case=r["case"],
                seed=int(r["seed"]),
                first=r["first"],
                optimum=opt,
                fifo=a,
                tail=b,
                fifo_spent=int(r["fifo_spent"]),
                tail_spent=int(r["tail_spent"]),
                cap=int(r["total_evaluations"]) * doc["primary_pct"] // 100,
                delta_pp=None if a is None or b is None else 100 * (b - a) / opt,
            )
        )
    values = [p["delta_pp"] for p in pairs if p["delta_pp"] is not None]
    return dict(
        protocol=lab.digest(doc),
        planned=len(pairs),
        both=len(values),
        missing_fifo=sum(p["fifo"] is None for p in pairs),
        missing_tail=sum(p["tail"] is None for p in pairs),
        mean_pp=sum(values) / len(values) if values else None,
        pairs=pairs,
    )


def analyze(root, deep=False, expected=None):
    doc = read(root, expected)
    if deep:
        for _ in lab.archive(root / "study", deep=True):
            pass
    a = doc["analysis"]
    return summary(doc, compare(root / "study", a["fractions"], a["deadlines_ms"], a["target_gap"]))


def export(root, output, expected=None):
    doc = read(root, expected)
    result = analyze(root, expected=lab.digest(doc))
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        inner = Path(temp) / "evidence.zip"
        evidence.build(root / "study", inner, **doc["analysis"])
        path = Path(temp) / "frozen.zip"
        with ZipFile(path, "w") as z:
            for name, data in [
                ("protocol.json", lab.pack(doc)),
                ("primary.json", lab.pack(result)),
                ("evidence.zip", inner.read_bytes()),
            ]:
                z.writestr(ZipInfo(name), data)
        verify_bundle(path, lab.digest(doc))
        lab.install(path, output)
    return result


def verify_bundle(path, expected=None, deep=False):
    with ZipFile(path) as z, tempfile.TemporaryDirectory() as temp:
        require(
            sorted(z.namelist()) == ["evidence.zip", "primary.json", "protocol.json"],
            "invalid_bundle",
        )
        require(
            all(
                i.file_size <= (evidence.MAX_ARCHIVE if i.filename == "evidence.zip" else 2**22)
                for i in z.infolist()
            ),
            "oversize",
        )
        inner = Path(temp) / "evidence.zip"
        with z.open("evidence.zip") as src, inner.open("xb") as dst:
            shutil.copyfileobj(src, dst)
        manifest = evidence.verify(inner, deep=deep)
        with ZipFile(inner) as data:
            plan = json.loads(data.read("study/plan.json"))["plan"]
            raw = z.read("protocol.json")
            doc = check(
                raw, plan, expected if expected is not None else hashlib.sha256(raw).hexdigest()
            )
            require(
                lab.pack(manifest["analysis"]) == lab.pack(doc["analysis"]), "analysis_mismatch"
            )
            result = summary(doc, csv.DictReader(io.StringIO(data.read("paired.csv").decode())))
            require(z.read("primary.json") == lab.pack(result), "primary_mismatch")
            return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("freeze", "run", "verify", "export"):
        p = commands.add_parser(name)
        p.add_argument("root", type=Path)
        if name == "freeze":
            p.add_argument("--cases", nargs="+", default=["ft06", "ft10"])
            p.add_argument("--seeds", type=int, nargs="+", default=[11, 23])
            for k, v in dict(
                agents=128, workers=2, layers=4, explore=10, primary_pct=25, target_gap=20
            ).items():
                p.add_argument("--" + k.replace("_", "-"), type=int, default=v)
        else:
            p.add_argument("--expected-sha256", required=name == "run")
        if name == "export":
            p.add_argument("-o", "--output", type=Path, required=True)
        if name == "verify":
            p.add_argument("--deep", action="store_true")
    args = vars(parser.parse_args())
    action = args.pop("action")
    root = args.pop("root")
    expected = args.pop("expected_sha256", None)
    if action == "freeze":
        print(freeze(root, **args))
        return
    if action == "run":
        run(root, expected)
    if action == "export":
        result = export(root, args["output"], expected)
    elif root.is_file():
        result = verify_bundle(root, expected, args.get("deep", False))
    else:
        result = analyze(root, args.get("deep", False), expected)
    print(json.dumps({k: v for k, v in result.items() if k != "pairs"}))


if __name__ == "__main__":
    main()
