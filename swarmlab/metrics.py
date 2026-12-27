"""Pure analysis. Intervals are half open. Unknown is never zero."""

from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from graphlib import TopologicalSorter, CycleError
from .contract import validate
from .review import review_points, summarize_concurrency
from .scheduling import diagnose_schedule


def clock(row):
    s = row["source"]
    return (s["producer_id"], s["session_id"], s["clock_id"])


def elapsed(x, y):
    if not x or not y:
        return None
    a, b = x["source"], y["source"]
    if clock(x) == clock(y) and "mono_us" in a and "mono_us" in b:
        d = (b["mono_us"] - a["mono_us"]) / 1000
    elif clock(x) == clock(y) or a.get("uncertainty_ms") == b.get("uncertainty_ms") == 0:
        d = round(
            (
                datetime.fromisoformat(y["timestamp"]) - datetime.fromisoformat(x["timestamp"])
            ).total_seconds()
            * 1000
        )
    else:
        return None
    return d if d >= 0 else None


def union(pairs):
    total = 0
    end = float("-inf")
    for a, b in sorted(pairs):
        total += max(0, b - max(a, end))
        end = max(b, end)
    return total


def analyze(rows):
    events, digest = validate(rows)
    groups = defaultdict(list)
    issues = set()
    streams = defaultdict(list)
    for e in events:
        groups[e["event_type"]].append(e)
        streams[clock(e)[:2]].append(e)
    for stream in streams.values():
        end = [e for e in stream if e["event_type"] == "source.closed"]
        seq = {e["source"].get("seq") for e in stream}
        if len(end) != 1 or None in seq:
            issues.add("coverage_unknown")
        else:
            last = end[0]["attributes"]["last_data_seq"] + 1
            if (
                end[0]["source"]["seq"] != last
                or last != len(seq)
                or min(seq) != 1
                or max(seq) != last
                or end[0]["attributes"]["dropped_count"]
            ):
                issues.add("sequence_gap")

    def one(items):
        if len(items) > 1:
            issues.add("ambiguous_pair")
        return items[0] if len(items) == 1 else None

    def by(key, *kinds):
        res = defaultdict(list)
        for k in kinds:
            for row in groups[k]:
                res[row["attributes"][key]].append(row)
        return res

    def match(items, *names):
        return one([x for x in items if x["event_type"] in names])

    start = one(groups["run.started"])
    end = one(groups["run.completed"] + groups["run.failed"] + groups["run.cancelled"])
    wall = elapsed(start, end)
    if wall is None:
        issues.add("wall_unknown")
    intervals = []

    def interval(label, x, y):
        d = elapsed(x, y)
        a = elapsed(start, x)
        b = elapsed(start, y)
        if (
            d is None
            or a is None
            or b is None
            or abs(b - a - d) > 1
            or (wall is not None and b > wall)
        ):
            issues.add("clock_or_pair_unknown")
            return
        intervals.append(
            dict(
                kind=label,
                task=x.get("task_id", "-"),
                actor=x.get("agent_instance_id"),
                start=a,
                end=b,
                evidence=[x["event_id"], y["event_id"]],
            )
        )

    for items in by("activity_id", "activity.started", "activity.ended").values():
        x, y = match(items, "activity.started"), match(items, "activity.ended")
        if (
            not x
            or not y
            or x["attributes"]["kind"] == "unknown"
            or x["attributes"]["kind"] != y["attributes"]["kind"]
            or any(x[k] != y[k] for k in ("task_id", "agent_instance_id", "attempt_id"))
        ):
            issues.add("activity_unmatched")
            continue
        interval("active", x, y)
    for items in by("wait_id", "task.waiting", "task.resumed").values():
        x, y = match(items, "task.waiting"), match(items, "task.resumed")
        if (
            not x
            or not y
            or x["task_id"] != y["task_id"]
            or x["attributes"]["reason"] != y["attributes"]["reason"]
        ):
            issues.add("wait_unmatched")
            continue
        interval(x["attributes"]["reason"], x, y)
    requests = defaultdict(list)
    for name in ["resource.queued", "resource.acquired", "resource.rejected", "resource.cancelled"]:
        for row in groups[name]:
            a = row["attributes"]
            requests[(a["resource_id"], a["request_id"])].append(row)
    for items in requests.values():
        x = match(items, "resource.queued")
        if x:
            interval(
                "queue",
                x,
                match(items, "resource.acquired", "resource.cancelled", "resource.rejected"),
            )

    def summary(active):
        selected = [i for i in intervals if (i["kind"] == "active") == active]
        return union([(i["start"], i["end"]) for i in selected]) if selected else None

    active = defaultdict(list)
    for i in intervals:
        if i["kind"] == "active":
            active[i["actor"]].append((i["start"], i["end"]))
    handoffs = []
    for key, items in by("handoff_id", *[k for k in groups if k.startswith("handoff.")]).items():
        sent, received, ack, processing = [
            match(items, "handoff." + s)
            for s in ["sent", "received", "accepted", "processing_started"]
        ]
        if not all([sent, received, ack, processing]):
            issues.add("handoff_incomplete")
        if any(
            len({e["attributes"][k] for e in items if k in e["attributes"]}) > 1
            for k in ["source_task_id", "target_task_id", "source_agent_id", "target_agent_id"]
        ):
            issues.add("handoff_conflict")
            continue
        handoffs.append(
            dict(
                id=key,
                sender=next(
                    (
                        x["attributes"]["source_agent_id"]
                        for x in items
                        if "source_agent_id" in x["attributes"]
                    ),
                    None,
                ),
                recipient=next(
                    (
                        x["attributes"]["target_agent_id"]
                        for x in items
                        if "target_agent_id" in x["attributes"]
                    ),
                    None,
                ),
                from_task=next(
                    (
                        x["attributes"]["source_task_id"]
                        for x in items
                        if "source_task_id" in x["attributes"]
                    ),
                    None,
                ),
                to_task=next(
                    (
                        x["attributes"]["target_task_id"]
                        for x in items
                        if "target_task_id" in x["attributes"]
                    ),
                    None,
                ),
                received_ms=elapsed(sent, received),
                after_ack_ms=elapsed(ack, processing),
                total_ms=elapsed(sent, processing),
                ack=bool(ack),
                evidence=[x["event_id"] for x in items],
            )
        )
    terms = by("call_id", "model.request", "model.response", "model.failed")
    calls = []
    tokens = covered = 0
    for call_id, items in terms.items():
        row = match(items, "model.response", "model.failed")
        a = row["attributes"] if row else {}
        request = match(items, "model.request")
        reason = a.get("reason_code", "")
        calls.append(
            dict(
                id=call_id,
                task=items[0].get("task_id", "-"),
                latency=elapsed(request, row),
                success=None if not row else row["event_type"] == "model.response",
                reason=(
                    reason
                    if reason
                    in ("gaierror", "transient", "TimeoutError", "http_429", "http_401", "http_402")
                    else ""
                ),
                input=a.get("input_tokens"),
                output=a.get("output_tokens"),
                basis=a.get("usage_kind", "missing"),
                evidence=[e["event_id"] for e in items],
            )
        )
        if not request:
            issues.add("orphan_call")
        if a.get("usage_kind") == "estimated":
            issues.add("estimated_usage")
        if "input_tokens" in a and "output_tokens" in a:
            tokens += a["input_tokens"] + a["output_tokens"]
            covered += 1
        else:
            issues.add("usage_missing")
    charges = {}
    sums = defaultdict(Decimal)
    billed = set()
    for row in groups["cost.recorded"]:
        a = row["attributes"]
        uid = (a["basis"], a["charge_id"])
        if uid in charges:
            if charges[uid] != a:
                raise ValueError("charge_conflict")
            continue
        charges[uid] = a
        sums[a["basis"] + " " + a["currency"]] += Decimal(a["amount"])
        if a["basis"] == "billed" and a["category"] == "model" and a["call_id"] in terms:
            billed.add(a["call_id"])
    if len(billed) < len(terms):
        issues.add("billing_missing")
    verdicts = [
        x
        for x in groups["evaluation.recorded"]
        if "task_id" not in x and "artifact_version_id" not in x
    ]
    final = one(verdicts)
    quality = final["attributes"]["outcome"] if final else "unknown"
    if quality not in ("pass", "fail"):
        issues.add("quality_unknown")
    edges = []
    graph = TopologicalSorter()
    tasks = {e["task_id"] for e in groups["task.created"]}
    for row in groups["dependency.declared"]:
        a = row["attributes"]
        if a["dependency_source"] == "declared" and a["dependency_type"] == "FS":
            x, y = a["predecessor_task_id"], a["successor_task_id"]
            if x not in tasks or y not in tasks:
                issues.add("orphan_dependency")
            graph.add(y, x)
            edges.append([x, y, row["event_id"]])
        else:
            issues.add("excluded_edge")
    try:
        graph.prepare()
    except CycleError:
        issues.add("dependency_cycle")
    if not start or start["attributes"].get("dependency_capture") != "complete":
        issues.add("dependency_unknown")
    retries = []
    for row in groups["retry.started"]:
        prior = row["attributes"]["prior_attempt_id"]
        failure = one(
            [
                e
                for e in groups["attempt.failed"]
                if e["attempt_id"] == prior and e["task_id"] == row["task_id"]
            ]
        )
        success = one(
            [
                e
                for e in groups["task.completed"]
                if e["attempt_id"] == row["attempt_id"] and e["task_id"] == row["task_id"]
            ]
        )
        retries.append(
            dict(
                task=row["task_id"],
                prior=prior,
                next=row["attempt_id"],
                technical_ms=elapsed(failure, success),
                evidence=[e["event_id"] for e in (failure, row, success) if e],
            )
        )
    for row in groups["scheduler.decision"]:
        if row["attributes"]["set_coverage"] != "complete":
            issues.add("decision_incomplete")
    if not groups["activity.started"]:
        issues.add("activity_unobserved")
    ev = [
        dict(
            id=e["event_id"],
            kind=e["event_type"],
            task=e.get("task_id", "-"),
            actor=e.get("agent_id"),
            attempt=e.get("attempt_id"),
            at=elapsed(start, e),
            status=e["status"],
        )
        for e in events
    ]
    decisions = []
    for event in groups["scheduler.decision"]:
        a = event["attributes"]
        choices = a.get("candidate_actions", [])
        decisions.append(
            dict(
                id=a["decision_id"],
                event=event["event_id"],
                coverage=a["set_coverage"],
                selected=a["selected_action"],
                policy=a["policy_name"],
                version=a["policy_version"],
                mode=a["logging_mode"],
                actions=[
                    dict(
                        id=c["action_id"],
                        p=c.get("probability"),
                        feasible=(
                            c["action_id"] in a["feasible_actions"]
                            if "feasible_actions" in a
                            else None
                        ),
                    )
                    for c in choices
                ],
            )
        )
    report = dict(
        concurrency=summarize_concurrency(intervals),
        decisions=decisions,
        digest=digest,
        run=events[0]["run_id"],
        source=start["attributes"].get("framework", "unknown") if start else "unknown",
        events=ev,
        duplicates=len(rows) - len(events),
        issues=sorted(issues),
        tasks=len(tasks),
        attempts=len(groups["task.started"]),
        wall_ms=wall,
        active_ms=summary(True),
        waiting_ms=summary(False),
        labor_ms=sum(map(union, active.values())) if active else None,
        quality=quality,
        outcome=end["attributes"].get("outcome", "unknown") if end else "unknown",
        intervals=intervals,
        handoffs=handoffs,
        retries=retries,
        edges=edges,
        calls=calls,
        known_tokens=tokens if covered else None,
        usage_covered=covered,
        model_calls=len(terms),
        billed_covered=len(billed),
        charges={k: str(v) for k, v in sums.items()},
    )
    report["points"] = review_points(report)
    report["schedule"] = diagnose_schedule(groups, report, issues, union)
    return report
