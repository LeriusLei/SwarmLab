"""Build and check a portable evidence bundle from one complete MAROW study."""

import argparse
from collections import defaultdict
import csv
from fractions import Fraction
import gzip
from hashlib import file_digest, sha256
from itertools import chain
import json
from pathlib import Path
import re
import shutil
import tempfile
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile, ZipInfo
import zlib

from .compare import compare
from .jobshop import DATA, require
from .lab import archive, blocks, digest, install, pack, pair_file, read_plan


SCHEMA = "marow.evidence.1"
MAX_MEMBER = 64 * 1024**2
MAX_ARCHIVE = 1024**3
MAX_MEMBERS = 10_000
MAX_MANIFEST = 2 * 1024**2
DEFAULT_FRACTIONS = (1, 5, 10, 25, 50, 75, 100)
DEFAULT_DEADLINES = (100, 500, 1000)
STUDY_FILE = re.compile(r"study/(?:plan\.json|[a-z0-9]+-[0-9]+(?:\.json\.gz|-[0-9]+\.start))")
TABLES = ("paired.csv", "summary.csv", "REPORT.md")
SUMMARY_FIELDS = (
    "scope",
    "case",
    "mode",
    "cap",
    "planned_pairs",
    "both_observed",
    "fifo_only",
    "tail_only",
    "neither_observed",
    "tail_wins",
    "ties",
    "fifo_wins",
    "mean_tail_minus_fifo_gap_pp",
)


def path_digest(path):
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def source_files():
    return {"datasets/jobshop.json": DATA} | {
        f"marow/{name}": Path(__file__).with_name(name)
        for name in ("__init__.py", "jobshop.py", "lab.py", "compare.py", "evidence.py")
    }


def bounded_read(path, limit):
    require(path.is_file() and not path.is_symlink(), "missing_or_unsafe_source_file")
    with path.open("rb") as handle:
        raw = handle.read(limit + 1)
    require(len(raw) <= limit, "study_file_too_large")
    return raw


def snapshot(source, destination):
    destination.mkdir()
    (destination / "plan.json").write_bytes(bounded_read(source / "plan.json", 64_000))
    plan = read_plan(destination)
    pairs = [pair_file(source, case, seed) for case, seed, _ in blocks(plan)]
    markers = sorted(source.glob("*.start"))
    check_sizes(path.stat().st_size for path in chain(pairs, markers))
    for path in pairs:
        (destination / path.name).write_bytes(bounded_read(path, MAX_MEMBER))
    for path in markers:
        require(STUDY_FILE.fullmatch(f"study/{path.name}"), "invalid_attempt_name")
        (destination / path.name).write_bytes(bounded_read(path, 64))


def strict_keys(record, keys):
    require(type(record) is dict and set(record) == set(keys.split()), "unexpected_archive_fields")


def study_inventory(root, plan):
    """Validate the publishable projection of a locally produced algorithmic archive."""
    env = plan["environment"]
    strict_keys(env, "python os cpus start perf_resolution_s cpu_resolution_s")
    require(
        re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", env["python"])
        and re.fullmatch(r"[A-Za-z0-9_-]{1,24}", env["os"])
        and (env["cpus"] is None or type(env["cpus"]) is int and env["cpus"] > 0)
        and env["start"] == "spawn"
        and all(
            type(env[key]) in (int, float) and 0 < env[key] < 1
            for key in ("perf_resolution_s", "cpu_resolution_s")
        ),
        "invalid_environment_metadata",
    )
    strict_keys(json.loads((root / "plan.json").read_bytes()), "plan sha256")
    plan_hash = digest(plan)
    prefixes = {f"{case}-{seed}" for case, seed, _ in blocks(plan)}
    pairs = {f"{prefix}.json.gz" for prefix in prefixes}
    markers = set()
    for path in sorted(root.glob("*.start")):
        prefix, _, attempt = path.stem.rpartition("-")
        require(
            prefix in prefixes
            and re.fullmatch(r"(?:0|[1-9][0-9]{0,19})", attempt)
            and bounded_read(path, 64) == plan_hash.encode(),
            "invalid_attempt",
        )
        markers.add(path.name)
    expected = {"plan.json"} | pairs | markers
    require({p.name for p in root.iterdir()} == expected, "unexpected_study_files")
    for name in sorted(pairs):
        path = root / name
        limit = plan["agents"] * 2400 + 10000
        with gzip.open(path, "rb") as handle:
            raw = handle.read(limit + 1)
        require(len(raw) <= limit, "large_pair")
        doc = json.loads(raw)
        strict_keys(doc, "pair sha256")
        pair = doc["pair"]
        strict_keys(pair, "plan case seed graph runs attempt")
        for run in pair["runs"]:
            strict_keys(run, "policy waves")
            for wave in run["waves"]:
                strict_keys(wave, "chosen commit rows")
                for row in wave["rows"]:
                    strict_keys(
                        row, "id ready options greedy prob sent worker start end cpu solution"
                    )
    return {f"study/{name}": root / name for name in sorted(expected)}, len(markers) - len(pairs)


def configuration(fractions, deadlines_ms, target_gap):
    require(
        type(fractions) in (tuple, list)
        and type(deadlines_ms) in (tuple, list)
        and len(fractions) <= 100
        and len(deadlines_ms) <= 100
        and all(type(v) is int and 0 < v <= 100 for v in fractions)
        and all(type(v) is int and 0 < v <= 2**31 - 1 for v in deadlines_ms)
        and type(target_gap) is int
        and 0 <= target_gap <= 10000
        and len(fractions) == len(set(fractions))
        and len(deadlines_ms) == len(set(deadlines_ms))
        and len(fractions) + len(deadlines_ms) > 0,
        "bad_thresholds",
    )
    return {
        "fractions": sorted(fractions),
        "deadlines_ms": sorted(deadlines_ms),
        "target_gap": target_gap,
    }


def write_results(folder, plan, config, uncommitted, deep=False):
    study = folder / "study"
    if deep:
        # Carry out solver replay on verified archived pairs. Recorded elapsed time
        # remains an observation from the original machine.
        for _ in archive(study, deep=True):
            pass
    rows = compare(study, config["fractions"], config["deadlines_ms"], config["target_gap"])
    counts = defaultdict(lambda: defaultdict(int))
    with (folder / "paired.csv").open("w", encoding="utf-8", newline="") as output:
        first = next(rows)
        writer = csv.DictWriter(output, fieldnames=tuple(first), lineterminator="\n")
        writer.writeheader()
        for row in chain((first,), rows):
            writer.writerow(row)
            count_row(counts, row)
    summary = []
    for (mode, cap, case), values in sorted(counts.items()):
        row = {"scope": "case" if case else "all", "case": case, "mode": mode, "cap": cap}
        row.update({field: values[field] for field in SUMMARY_FIELDS[4:-1]})
        observed = row["both_observed"]
        row["mean_tail_minus_fifo_gap_pp"] = (
            f'{float(values["gap_sum"] / observed):.6f}' if observed else ""
        )
        summary.append(row)
    with (folder / "summary.csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=SUMMARY_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(summary)
    (folder / "REPORT.md").write_text(
        markdown(plan, config, summary, uncommitted), encoding="utf-8", newline="\n"
    )


def count_row(counts, row):
    fifo, tail = row["fifo_objective"], row["tail_objective"]
    for case in ("", row["case"]):
        group = counts[row["mode"], row["cap"], case]
        group["planned_pairs"] += 1
        if fifo is None or tail is None:
            availability = (
                "fifo_only"
                if fifo is not None
                else "tail_only" if tail is not None else "neither_observed"
            )
            group[availability] += 1
            continue
        group["both_observed"] += 1
        delta = row["tail_minus_fifo"]
        winner = "tail_wins" if delta < 0 else "fifo_wins" if delta > 0 else "ties"
        group[winner] += 1
        group["gap_sum"] += Fraction(100 * delta, row["optimum"])


def markdown(plan, config, summary, uncommitted):
    lines = [
        "# MAROW scheduling evidence",
        "",
        f"Plan SHA-256 `{digest(plan)}`.",
        "",
        f"Complete pairs {len(plan['cases']) * len(plan['seeds'])}. Uncommitted attempts {uncommitted}.",
        f"Each policy has {plan['agents']} logical algorithmic agents and {plan['workers']} local workers.",
        f"The full-run quality target is at most {config['target_gap']}% above the benchmark optimum.",
        "",
        "The paired unit is a case and seed. Cutoffs reuse pairs, and the same seed "
        "reuses a dependency graph across cases. The table describes this archive.",
        "",
        "| Cutoff | Pairs | Both | FIFO only | Tail only | Neither | Tail wins | Ties | FIFO wins | Mean gap difference (pp) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in summary:
        if row["scope"] == "all":
            cutoff = (
                f"{row['cap']}% evaluations"
                if row["mode"] == "evaluations_pct"
                else f"{row['cap']} ms"
            )
            lines.append(
                "| "
                + " | ".join([cutoff] + [str(row[k]) or "—" for k in SUMMARY_FIELDS[4:]])
                + " |"
            )
    lines += [
        "",
        "The mean gap uses pairs with both objectives. For each such pair it equals "
        "100 × (tail objective − FIFO objective) / case optimum. "
        "A negative value favors tail. Solution availability is counted separately.",
        "",
        "Each cutoff uses the best objective from the last fully committed batch within the "
        "budget or deadline. In paired.csv, hit_target_ns and censor_ns describe the full run "
        "and repeat across cutoff rows. An empty field records an unavailable observation.",
        "",
        "The bundle contains the plan, archived attempts, solver and analyzer source, "
        "and the benchmark data required to regenerate these tables. Integrity hashes "
        "bind the contents and leave authorship unverified.",
        "",
    ]
    return "\n".join(lines)


def file_record(path):
    return {"bytes": path.stat().st_size, "sha256": path_digest(path)}


def manifest(files, plan, config, uncommitted):
    return {
        "schema": SCHEMA,
        "study_kind": "algorithmic_jobshop",
        "plan_sha256": digest(plan),
        "engine_sha256": plan["code"],
        "benchmark_sha256": plan["data"],
        "planned_pairs": len(plan["cases"]) * len(plan["seeds"]),
        "uncommitted_attempts": uncommitted,
        "analysis": config,
        "validation": "archive_witness_and_paired_reanalysis",
        "files": {name: file_record(path) for name, path in files.items()},
    }


def check_sizes(sizes):
    sizes = list(sizes)
    require(
        len(sizes) <= MAX_MEMBERS
        and max(sizes, default=0) <= MAX_MEMBER
        and sum(sizes) <= MAX_ARCHIVE,
        "bundle_size_limit",
    )


def build(
    source, output, *, fractions=DEFAULT_FRACTIONS, deadlines_ms=DEFAULT_DEADLINES, target_gap=20
):
    config = configuration(fractions, deadlines_ms, target_gap)
    require(output.suffix.lower() == ".zip", "use_zip_output")
    if output.exists():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory(prefix=".marow-", dir=output.parent) as temporary:
        folder = Path(temporary)
        snapshot(source, folder / "study")
        plan = read_plan(folder / "study")
        files, missing = study_inventory(folder / "study", plan)
        for name, source_path in source_files().items():
            target = folder / name
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(source_path.read_bytes().replace(b"\r\n", b"\n"))
            files[name] = target
        write_results(folder, plan, config, missing)
        files.update({name: folder / name for name in TABLES})
        document = manifest(files, plan, config, missing)
        manifest_bytes = pack(document) + b"\n"
        require(len(manifest_bytes) <= MAX_MANIFEST, "manifest_size_limit")
        check_sizes([len(manifest_bytes), *(info["bytes"] for info in document["files"].values())])
        staged = folder / "bundle.zip"
        with ZipFile(staged, "w", compression=ZIP_DEFLATED) as bundle:
            # Fixed metadata and ordering avoid embedding local paths or time of export.
            for name in sorted(files):
                info = ZipInfo(name)
                info.compress_type = ZIP_DEFLATED
                with files[name].open("rb") as src, bundle.open(info, "w") as dest:
                    shutil.copyfileobj(src, dest)
            bundle.writestr(ZipInfo("manifest.json"), manifest_bytes, compress_type=ZIP_DEFLATED)
        install(staged, output)
        return document


def verify(path, *, deep=False):
    sources = source_files()
    static = {*sources, *TABLES, "manifest.json"}
    with ZipFile(path) as bundle, tempfile.TemporaryDirectory(prefix="marow-verify-") as temporary:
        members = bundle.infolist()
        names = {m.filename for m in members}
        check_sizes(m.file_size for m in members)
        require(len(names) == len(members) and static <= names, "missing_or_duplicate_entries")
        require(bundle.getinfo("manifest.json").file_size <= MAX_MANIFEST, "manifest_size_limit")
        study_names = sorted(names - static)
        require(all(STUDY_FILE.fullmatch(name) for name in study_names), "unexpected_entry")
        document = json.loads(bundle.read("manifest.json"))
        require(document["schema"] == SCHEMA, "unknown_bundle_format")
        require(set(document["files"]) == names - {"manifest.json"}, "invalid_file_manifest")
        for name in sorted(names - {"manifest.json"}):
            info = bundle.getinfo(name)
            with bundle.open(info) as handle:
                actual = {
                    "bytes": info.file_size,
                    "sha256": file_digest(handle, "sha256").hexdigest(),
                }
            require(actual == document["files"][name], "integrity_mismatch")
        for name, source in sources.items():
            trusted = sha256(source.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            require(document["files"][name]["sha256"] == trusted, "bundled_code_or_data_mismatch")
        folder = Path(temporary)
        (folder / "study").mkdir()
        for name in study_names:
            with bundle.open(name) as src, (folder / name).open("xb") as dest:
                shutil.copyfileobj(src, dest)
        study = folder / "study"
        plan = read_plan(study)
        files, missing = study_inventory(study, plan)
        config = configuration(**document["analysis"])
        write_results(folder, plan, config, missing, deep)
        files.update({name: folder / name for name in TABLES})
        expected = manifest(files, plan, config, missing)
        # Source bytes were compared with the trusted, line-ending-normalized checkout.
        expected["files"].update({name: document["files"][name] for name in sources})
        require(pack(expected) == pack(document), "analysis_does_not_reproduce")
        return document


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("build")
    make.add_argument("study", type=Path)
    make.add_argument("-o", "--output", required=True, type=Path)
    make.add_argument("--fractions", nargs="*", type=int, default=DEFAULT_FRACTIONS)
    make.add_argument("--deadlines-ms", nargs="*", type=int, default=DEFAULT_DEADLINES)
    make.add_argument("--target-gap", type=int, default=20)
    check = commands.add_parser("verify")
    check.add_argument("bundle", type=Path)
    check.add_argument("--deep", action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "build":
            result = build(
                args.study,
                args.output,
                fractions=args.fractions,
                deadlines_ms=args.deadlines_ms,
                target_gap=args.target_gap,
            )
            print(f"Built {args.output.name} with {result['planned_pairs']} complete pairs.")
        else:
            result = verify(args.bundle, deep=args.deep)
            print(f"Verified {result['planned_pairs']} complete pairs and regenerated tables.")
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        EOFError,
        IndexError,
        StopIteration,
        BadZipFile,
        zlib.error,
    ) as error:
        parser.exit(2, f"evidence: {error}\n")


if __name__ == "__main__":
    main()
