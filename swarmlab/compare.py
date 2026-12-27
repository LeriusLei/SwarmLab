"""Reproducible paired outcomes at fixed work budgets and absolute deadlines."""

import argparse
import csv
from pathlib import Path
import sys

from .jobshop import benchmarks, require
from .lab import archive, read_plan, POLICIES


def outcomes(run, total, optimum, cuts, deadlines, gap):
    best = None
    cost = 0
    points = []
    hit = None
    for wave in run["waves"]:
        for row in wave["rows"]:
            cost += total[row["id"]]
            value = row["solution"][0]
            best = value if best is None else min(value, best)
        points.append((cost, wave["commit"], best))
        if hit is None and 100 * best <= (100 + gap) * optimum:
            hit = wave["commit"]
    data = {}
    for mode, values in (("evaluations_pct", cuts), ("deadline_ms", deadlines)):
        for v in values:
            cap = cost * v // 100 if mode == "evaluations_pct" else v * 1_000_000
            pos = 0 if mode == "evaluations_pct" else 1
            last = next((p for p in reversed(points) if p[pos] <= cap), None)
            data[(mode, v)] = dict(
                spent=last[0] if last else 0,
                objective=last[2] if last else None,
                hit_target_ns=hit,
                censor_ns=points[-1][1] if hit is None else None,
                wall_ns=points[-1][1],
            )
    return data


def compare(root, cuts, deadlines, gap):
    require(
        all(0 < v <= 100 for v in cuts)
        and all(v > 0 for v in deadlines)
        and 0 <= gap <= 10000
        and len(set(cuts)) == len(cuts)
        and len(set(deadlines)) == len(deadlines)
        and bool(cuts or deadlines),
        "bad_thresholds",
    )
    plan = read_plan(root)
    cases = benchmarks()
    for pair in archive(root):
        optimum = cases[pair["case"]]["optimum"]
        work = [x["work"] for x in pair["graph"]]
        runs = {r["policy"]: outcomes(r, work, optimum, cuts, deadlines, gap) for r in pair["runs"]}
        for (mode, v), a in runs["fifo"].items():
            b = runs["tail"][mode, v]
            row = dict(
                plan=pair["plan"],
                case=pair["case"],
                seed=pair["seed"],
                first=pair["runs"][0]["policy"],
                agents=plan["agents"],
                workers=plan["workers"],
                explore_pct=plan["explore"],
                optimum=optimum,
                target_gap_pct=gap,
                total_evaluations=sum(work),
                mode=mode,
                cap=v,
            )
            for k in POLICIES:
                row.update({f"{k}_{field}": value for field, value in runs[k][mode, v].items()})
            x, y = a["objective"], b["objective"]
            row["both_observed"] = int(x is not None and y is not None)
            row["tail_minus_fifo"] = y - x if row["both_observed"] else None
            yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--fractions", nargs="*", type=int, default=[1, 5, 10, 25, 50, 75, 100])
    parser.add_argument("--deadlines-ms", nargs="*", type=int, default=[100, 500, 1000])
    parser.add_argument("--target-gap", type=int, default=20)
    args = parser.parse_args()
    # Validate every pair before emitting the first line.
    try:
        rows = list(compare(args.root, args.fractions, args.deadlines_ms, args.target_gap))
    except (ValueError, TypeError, KeyError, IndexError, EOFError, OSError) as err:
        parser.error(type(err).__name__)
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
