"""Replayable discrete-event study of centralized and hierarchical proposal review."""

import argparse
import csv
import heapq
import io
import json
from pathlib import Path
from random import Random
from statistics import median
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from .lab import digest, pack, publish


ARMS = ("hub", "pool", "exact", "proxy")
DEFAULTS = {
    "sizes": [128, 512, 2048, 4096],
    "seeds": [31, 47, 59, 83],
    "proposal_slots": 24,
    "review_slots": 8,
    "group_size": 16,
    "deadlines_ms": [150, 500, 1500],
}


def plan(options):
    if set(options) != set(DEFAULTS):
        raise ValueError("unexpected plan fields")
    for name, low, high in (
        ("proposal_slots", 1, 256),
        ("review_slots", 2, 64),
        ("group_size", 2, 64),
    ):
        if type(options[name]) is not int or not low <= options[name] <= high:
            raise ValueError(name)
    for name, low, high, count in (
        ("sizes", 16, 8192, 6),
        ("seeds", 0, 2**31 - 1, 8),
        ("deadlines_ms", 1, 60000, 8),
    ):
        values = options[name]
        if type(values) is not list or not 1 <= len(values) <= count:
            raise ValueError(name)
        if any(type(x) is not int or not low <= x <= high for x in values):
            raise ValueError(name)
        if values != sorted(set(values)):
            raise ValueError(name + " must be increasing and unique")
    if sum(options["sizes"]) * len(options["seeds"]) > 65536:
        raise ValueError("study size limit")
    return dict(
        schema="marow.scale.1",
        provenance="synthetic_discrete_event",
        source=digest(Path(__file__).read_text("utf8")),
        design=options,
        variants=list(ARMS),
        primary="Difference in simulated last root review completion, exact minus pooled central review, within size and seed.",
        secondary="Paired coordinator queue, bytes and review work; deadline coverage and regret; fully observed selection loss.",
        missing="No root decision at deadline yields null loss. Keep the run and report coverage.",
    )


def proposals(n, seed, slots):
    rng = Random(seed)
    lanes = [(0, i) for i in range(slots)]
    heapq.heapify(lanes)
    output = []
    for i in range(n):
        start, lane = heapq.heappop(lanes)
        end = start + rng.randint(8, 54)
        item = dict(
            proposal=i,
            slot=lane,
            start_ms=start,
            end_ms=end,
            score=rng.randrange(10000),
            noise=rng.randint(-2600, 2600),
            bytes=rng.randrange(256, 2049, 128),
        )
        output.append(item)
        heapq.heappush(lanes, (end, lane))
    return output


def percentile(values, pct):
    ordered = sorted(values)
    return ordered[(len(ordered) * pct + 99) // 100 - 1]


def simulate(items, arm, group_size, review_slots, deadlines):
    """FIFO inboxes with serial, pooled, or grouped review."""
    if arm not in ARMS:
        raise ValueError("unknown variant")
    routes = sorted(items, key=lambda p: (p["end_ms"], p["proposal"]))
    rows = []
    free = [0] * review_slots

    def review(item, ready, source, target, slot, size, count):
        arrival = ready + 2
        start = max(arrival, free[slot])
        end = start + 2 + (size + 511) // 512
        free[slot] = end
        rows.append(
            dict(
                src=source,
                dst=target,
                slot=slot,
                proposal=item["proposal"],
                score=item["score"],
                bytes=size,
                represented=count,
                sent_ms=ready,
                arrive_ms=arrival,
                start_ms=start,
                end_ms=end,
                wait_ms=start - arrival,
            )
        )
        return end

    if arm in ("hub", "pool"):
        for item in routes:
            slot = min(range(review_slots), key=free.__getitem__) if arm == "pool" else 0
            review(
                item,
                item["end_ms"],
                "agent-" + str(item["proposal"]),
                "root",
                slot,
                item["bytes"],
                1,
            )
    else:
        groups = {}
        for item in routes:
            group = item["proposal"] // group_size
            end = review(
                item,
                item["end_ms"],
                "agent-" + str(item["proposal"]),
                "group-" + str(group),
                1 + group % (review_slots - 1),
                item["bytes"],
                1,
            )
            groups.setdefault(group, []).append((item, end))
        summaries = []
        for group, members in groups.items():
            winner = min(
                (p for p, _ in members),
                key=lambda p: (p["score"] + (p["noise"] if arm == "proxy" else 0), p["proposal"]),
            )
            summaries.append((members[-1][1], group, winner, len(members)))
        for ready, group, winner, count in sorted(summaries):
            review(winner, ready, "group-" + str(group), "root", 0, 128, count)

    root = sorted((r for r in rows if r["dst"] == "root"), key=lambda r: r["end_ms"])
    baseline = min(p["score"] for p in items)
    by_deadline = []
    for limit in deadlines:
        seen = [r for r in root if r["end_ms"] <= limit]
        by_deadline.append(
            dict(
                deadline_ms=limit,
                represented=sum(r["represented"] for r in seen),
                regret=min(r["score"] for r in seen) - baseline if seen else None,
            )
        )
    stats = dict(
        finish_ms=root[-1]["end_ms"],
        root_p95_wait_ms=percentile([r["wait_ms"] for r in root], 95),
        root_messages=len(root),
        root_bytes=sum(r["bytes"] for r in root),
        messages=len(rows),
        bytes=sum(r["bytes"] for r in rows),
        review_work_ms=sum(r["end_ms"] - r["start_ms"] for r in rows),
        final_regret=min(r["score"] for r in root) - baseline,
        deadlines=by_deadline,
    )
    return stats, rows


def generate(doc):
    cfg = doc["design"]
    if pack(plan(cfg)) != pack(doc):
        raise ValueError("plan or source mismatch")
    scores = []
    proposal_rows, message_rows = io.StringIO(newline=""), io.StringIO(newline="")
    proposal_fields = [
        "agents",
        "seed",
        "proposal",
        "slot",
        "start_ms",
        "end_ms",
        "score",
        "noise",
        "bytes",
    ]
    message_fields = [
        "agents",
        "seed",
        "topology",
        "src",
        "dst",
        "slot",
        "proposal",
        "score",
        "bytes",
        "represented",
        "sent_ms",
        "arrive_ms",
        "start_ms",
        "end_ms",
        "wait_ms",
    ]
    pw = csv.DictWriter(proposal_rows, fieldnames=proposal_fields, lineterminator="\n")
    mw = csv.DictWriter(message_rows, fieldnames=message_fields, lineterminator="\n")
    pw.writeheader()
    mw.writeheader()
    for size in cfg["sizes"]:
        for seed in cfg["seeds"]:
            items = proposals(size, seed, cfg["proposal_slots"])
            pw.writerows(dict(agents=size, seed=seed, **p) for p in items)
            for arm in ARMS:
                stats, rows = simulate(
                    items, arm, cfg["group_size"], cfg["review_slots"], cfg["deadlines_ms"]
                )
                scores.append(dict(agents=size, seed=seed, topology=arm, **stats))
                mw.writerows(dict(agents=size, seed=seed, topology=arm, **r) for r in rows)
    pairs = io.StringIO(newline="")
    outcomes = [k for k in scores[0] if k != "deadlines"]
    writer = csv.DictWriter(
        pairs, fieldnames=outcomes + ["deadline_ms", "represented", "regret"], lineterminator="\n"
    )
    writer.writeheader()
    for record in scores:
        for cutoff in record["deadlines"]:
            writer.writerow({k: record[k] for k in outcomes} | cutoff)
    return {
        "plan.json": pack(doc),
        "results.json": pack(scores),
        "proposals.csv": proposal_rows.getvalue().encode(),
        "messages.csv": message_rows.getvalue().encode(),
        "outcomes.csv": pairs.getvalue().encode(),
    }


def create(protocol_path, stamp, output):
    raw = protocol_path.read_bytes()
    doc = json.loads(raw)
    if raw != pack(doc) or digest(doc) != stamp:
        raise ValueError("frozen protocol digest mismatch")
    contents = generate(doc)
    bundle = io.BytesIO()
    with ZipFile(bundle, "w") as z:
        for name, data in contents.items():
            z.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED, compresslevel=6)
    publish(output, bundle.getvalue())
    return doc


def verify(path, stamp=None):
    with ZipFile(path) as z:
        files = z.infolist()
        names = {"plan.json", "results.json", "proposals.csv", "messages.csv", "outcomes.csv"}
        if len(files) != len(names) or {i.filename for i in files} != names:
            raise ValueError("invalid evidence inventory")
        if any(i.file_size > (4096 if i.filename == "plan.json" else 64 * 1024**2) for i in files):
            raise ValueError("oversized evidence")
        doc = json.loads(z.read("plan.json"))
        if stamp is not None and digest(doc) != stamp:
            raise ValueError("protocol digest mismatch")
        for name, expected in generate(doc).items():
            if z.read(name) != expected:
                raise ValueError("replay mismatch in " + name)
        return dict(plan=doc, sha=digest(doc), rows=json.loads(z.read("results.json")))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest="command", required=True)
    freeze = modes.add_parser("freeze")
    freeze.add_argument("path", type=Path)
    for k, default in DEFAULTS.items():
        freeze.add_argument(
            "--" + k.replace("_", "-"),
            type=int,
            default=default,
            **({"nargs": "+"} if isinstance(default, list) else {})
        )
    run = modes.add_parser("run")
    run.add_argument("path", type=Path)
    run.add_argument("-o", "--output", required=True, type=Path)
    run.add_argument("--expected-sha256", required=True)
    check = modes.add_parser("verify")
    check.add_argument("path", type=Path)
    check.add_argument("--expected-sha256")
    args = cli.parse_args()
    try:
        if args.command == "freeze":
            doc = plan({k: getattr(args, k) for k in DEFAULTS})
            publish(args.path, pack(doc))
            print(digest(doc))
        elif args.command == "run":
            create(args.path, args.expected_sha256, args.output)
        else:
            result = verify(args.path, args.expected_sha256)
            for size in result["plan"]["design"]["sizes"]:
                rows = [r for r in result["rows"] if r["agents"] == size]
                summary = {
                    arm: median(r["finish_ms"] for r in rows if r["topology"] == arm)
                    for arm in ARMS
                }
                print(size, json.dumps(summary))
            print(result["sha"])
    except (OSError, ValueError, TypeError, KeyError, IndexError) as e:
        cli.error(str(e))


if __name__ == "__main__":
    main()
