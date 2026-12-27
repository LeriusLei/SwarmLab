"""Generate a portable report from instrumented or public sample runs."""

import argparse
import json
import sys
from pathlib import Path
from .contract import load, unique, reject_numbers
from .report_page import render
from .metrics import analyze


def read_input(path):
    if path.suffix.lower() != ".json":
        return load(path)
    from .bridge import decode

    with path.open("rb") as f:
        raw = f.read(4 * 1024 * 1024 + 1)
    if len(raw) > 4 * 1024 * 1024:
        raise ValueError("file_too_large")
    return decode(json.loads(raw, object_pairs_hook=unique, parse_constant=reject_numbers))


def main():
    ap = argparse.ArgumentParser(description="Swarmlab • offline run analysis")
    ap.add_argument("command", choices=["report", "analyze"])
    ap.add_argument("files", type=Path, nargs="*")
    ap.add_argument("--mast", type=Path, help="Projected MAST sample file from swarmlab.mast")
    ap.add_argument(
        "--lab",
        type=Path,
        action="append",
        help="Experiment folder or frozen protocol ZIP (repeatable)",
    )
    ap.add_argument("-o", "--output", type=Path)
    args = ap.parse_intermixed_args()
    if not args.files and not args.mast and not args.lab:
        ap.error("supply an event file, --mast or --lab")
    if args.lab and (args.command != "report" or len(args.lab) > 4):
        ap.error("use report with at most four labs")
    if len(args.files) > 20:
        ap.error("up to 20 files")
    try:
        reports = [analyze(read_input(path)) for path in args.files]
        if args.mast:
            from .mast import load_samples

            reports = load_samples(args.mast) + reports
        if args.command == "report":
            out = args.output or Path("Swarmlab.html")
            if out.suffix.lower() != ".html":
                ap.error("use .html")
            labs = []
            if args.lab:
                from .lab_report import project, project_bundle

                labs = [
                    project_bundle(root) if root.is_file() else project(root) for root in args.lab
                ]
            body = render(reports, labs)
        else:
            body = json.dumps(reports, indent=2)
            if not args.output:
                print(body)
                return
            out = args.output
            if out.suffix.lower() != ".json":
                ap.error("use .json")
        with out.open("x", encoding="utf8", newline="\n") as f:
            f.write(body)
        print("Created", out.name, len(reports), "snapshots")
    except (
        EOFError,
        IndexError,
        ValueError,
        OSError,
        RecursionError,
        OverflowError,
        KeyError,
        TypeError,
        AttributeError,
    ) as err:
        reason = (
            str(err)
            if type(err) is ValueError and str(err).replace("_", "").isalnum()
            else type(err).__name__
        )
        print("Rejected:", reason, file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
