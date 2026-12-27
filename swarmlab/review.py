"""Bounded projections for local exploration. No prompts or free-text labels."""

from collections import defaultdict


def summarize_concurrency(intervals):
    """Count distinct active instances. Coalesce touching intervals using a sweep."""
    changes = defaultdict(lambda: defaultdict(int))
    for i in intervals:
        if i["kind"] != "active" or i["start"] >= i["end"] or not i["actor"]:
            continue
        changes[i["start"]][i["actor"]] += 1
        changes[i["end"]][i["actor"]] -= 1
    live = {}
    steps = []
    for t, delta in sorted(changes.items()):
        for actor, d in delta.items():
            count = live.get(actor, 0) + d
            if count:
                live[actor] = count
            else:
                live.pop(actor, None)
        if not steps or steps[-1][1] != len(live):
            steps.append([t, len(live)])
    return steps


def review_points(report):
    """Anchor evidence and separate observed facts from questions for a human."""
    events = report["events"]
    points = []

    def mark(reason, subject, anchor, ids, ms=None):
        points.append(
            dict(
                rule=reason,
                subject=subject,
                anchor=anchor,
                evidence=list(dict.fromkeys(ids)),
                ms=ms,
            )
        )

    # A retry and a call failure can share a timestamp. Join only on an
    # explicit task/attempt pair. Never suppress an unrelated failure.
    failures = defaultdict(list)
    for e in events:
        if e["kind"] == "model.failed" and e["attempt"]:
            failures[e["task"], e["attempt"]].append(e["id"])
    covered = set()
    for r in report["retries"]:
        ids = r["evidence"]
        related = failures[r["task"], r["prior"]]
        covered.update(related)
        mark("retry", r["task"], ids[0], ids + related, r["technical_ms"])
    for i in report["intervals"]:
        if i["kind"] == "queue":
            mark("queue", i["task"], i["evidence"][0], i["evidence"], i["end"] - i["start"])
    for call in report["calls"]:
        ids = call["evidence"]
        if call["success"] is False and covered.isdisjoint(ids):
            mark("request_failed", call["task"], ids[-1], ids)
        if call["input"] is None or call["output"] is None:
            mark("usage", call["id"], ids[-1], ids)
    for h in report["handoffs"]:
        if h["total_ms"] is None or h["received_ms"] is None or not h["ack"]:
            mark("handoff", h["id"], h["evidence"][0], h["evidence"])
    for d in report["decisions"]:
        if d["coverage"] != "complete":
            mark("decision", d["id"], d["event"], [d["event"]])
    end = [x["id"] for x in events if x["kind"] == "run.completed"]
    if end and report["quality"] not in ("pass", "fail"):
        marks = [e["id"] for e in events if e["kind"] == "evaluation.recorded"]
        mark("quality", "run", end[0], marks + end)
    return points
