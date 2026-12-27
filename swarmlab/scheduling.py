"""Scheduling diagnostics from evidence already in the Swarmlab event contract."""

from collections import defaultdict
from datetime import datetime
from graphlib import CycleError, TopologicalSorter
from math import isclose


def by_task(rows):
    indexed = defaultdict(list)
    for row in rows:
        indexed[row["task_id"]].append(row)
    return indexed


def sole(rows):
    return rows[0] if len(rows) == 1 else None


def close(a, b):
    return isclose(a, b, rel_tol=0, abs_tol=1e-6)


def critical_path(groups, events, active, issues, wall, union):
    """Fixed observed service workload with declared zero-or-positive FS lags."""
    start = sole(groups["run.started"])
    finish = sole(groups["run.completed"])
    if not start or not finish or wall is None or finish["attributes"]["outcome"] != "success":
        return dict(reason="run_not_closed_successfully")
    if start["attributes"].get("sampling") != "full" or issues & {
        "coverage_unknown",
        "sequence_gap",
    }:
        return dict(reason="trace_incomplete")
    if start["attributes"].get("dependency_capture") != "complete":
        return dict(reason="dependency_capture_incomplete")
    created = by_task(groups["task.created"])
    starts = by_task(groups["task.started"])
    completed = by_task(groups["task.completed"])
    task_ids = set(created)
    if (
        not task_ids
        or task_ids != set(starts)
        or task_ids != set(completed)
        or any(len(rows) != 1 for rows in (*created.values(), *completed.values()))
        or finish["attributes"].get("expected_task_count") != len(task_ids)
        or groups["task.failed"]
        or groups["task.cancelled"]
    ):
        return dict(reason="task_lifecycle_incomplete")

    ends = {}
    first = {}
    services = {}
    evidence = {}
    attempt_ends = defaultdict(list)
    for row in groups["attempt.failed"] + groups["task.completed"]:
        attempt_ends[row["task_id"], row.get("attempt_id")].append(row)
    active_by_attempt = defaultdict(list)
    for i in active:
        opening = events[i["evidence"][0]]
        active_by_attempt[i["task"], opening["attempt"]].append(i)
    observed_starts = {i["evidence"][0] for i in active}
    if issues & {"activity_unmatched"} or observed_starts != {
        r["event_id"] for r in groups["activity.started"]
    }:
        return dict(reason="task_service_incomplete")

    seen_attempts = set()
    for task in sorted(task_ids):
        duration_pairs = []
        observed = set()
        begin = []
        successful = events[completed[task][0]["event_id"]]
        if completed[task][0]["attributes"]["outcome"] != "success":
            return dict(reason="task_lifecycle_incomplete")
        end = successful["at"]
        for attempt in starts[task]:
            opening = events[attempt["event_id"]]
            key = (task, opening["attempt"])
            terminal = sole(attempt_ends[key])
            if not opening["attempt"] or key in seen_attempts or terminal is None:
                return dict(reason="task_lifecycle_incomplete")
            seen_attempts.add(key)
            a, b = opening["at"], events[terminal["event_id"]]["at"]
            if a is None or b is None or end is None or not 0 <= a <= b <= end <= wall:
                return dict(reason="task_time_inconsistent")
            begin.append(a)
            spans = active_by_attempt[key]
            if not spans or any(not a <= i["start"] <= i["end"] <= b for i in spans):
                return dict(reason="task_service_incomplete")
            if not any(i["end"] > i["start"] for i in spans):
                return dict(reason="task_service_incomplete")
            for i in spans:
                duration_pairs.append((i["start"], i["end"]))
                observed.update(i["evidence"])
            observed.update((opening["id"], terminal["event_id"]))
        ends[task] = end
        first[task] = min(begin)
        services[task] = union(duration_pairs)
        evidence[task] = observed
    if set(active_by_attempt) != seen_attempts or set(attempt_ends) != seen_attempts:
        return dict(reason="task_service_incomplete")

    incoming = {t: {} for t in services}
    outgoing = {t: {} for t in services}
    for row in groups["dependency.declared"]:
        a = row["attributes"]
        u, v, lag = a["predecessor_task_id"], a["successor_task_id"], a["lag_ms"]
        if (
            a["dependency_source"] != "declared"
            or a["dependency_type"] != "FS"
            or u not in incoming
            or v not in incoming
            or lag < 0
        ):
            return dict(reason="dependency_unsupported")
        # Multiple lower bounds for the same pair are all enforced.
        incoming[v][u] = outgoing[u][v] = max(lag, incoming[v].get(u, 0))
        evidence[v].add(row["event_id"])
    try:
        order = tuple(TopologicalSorter(incoming).static_order())
    except CycleError:
        return dict(reason="dependency_cycle")
    if any(ends[u] + lag > first[v] + 1e-6 for v in order for u, lag in incoming[v].items()):
        return dict(reason="observed_dependency_violation")

    earliest, parent = {}, {}
    for task in order:
        predecessors = incoming[task]
        if predecessors:
            parent[task] = max(
                sorted(predecessors), key=lambda p: earliest[p] + services[p] + predecessors[p]
            )
            p = parent[task]
            earliest[task] = earliest[p] + services[p] + predecessors[p]
        else:
            earliest[task] = 0
    last = max(sorted(order), key=lambda t: earliest[t] + services[t])
    length = earliest[last] + services[last]
    path = [last]
    while path[-1] in parent:
        path.append(parent[path[-1]])
    latest = {}
    for task in reversed(order):
        latest[task] = min(
            (latest[v] - lag - services[task] for v, lag in outgoing[task].items()),
            default=length - services[task],
        )
    return dict(
        lower_bound_ms=length,
        path=list(reversed(path)),
        tasks=[
            dict(
                task=t,
                service_ms=services[t],
                earliest_ms=earliest[t],
                slack_ms=0 if close(latest[t], earliest[t]) else latest[t] - earliest[t],
                evidence=sorted(evidence[t]),
            )
            for t in order
        ],
        evidence=[start["event_id"], finish["event_id"]],
    )


def resource_pools(groups, events, wall):
    """Report only matched, observed renewable-resource leases."""
    records = defaultdict(lambda: defaultdict(list))
    for kind in ("resource.acquired", "resource.released"):
        for row in groups[kind]:
            a = row["attributes"]
            records[a["resource_id"], a["unit"], a["request_id"]][kind].append(row)
    leases = defaultdict(list)
    for (resource, unit, _request), pair in records.items():
        grant = sole(pair["resource.acquired"])
        release = sole(pair["resource.released"])
        if (
            grant is None
            or release is None
            or grant.get("task_id") != release.get("task_id")
            or grant.get("attempt_id") != release.get("attempt_id")
            or grant["attributes"]["quantity"] != release["attributes"]["quantity"]
        ):
            continue
        a, b = (events[r["event_id"]]["at"] for r in (grant, release))
        if a is not None and b is not None and 0 <= a <= b and (wall is None or b <= wall):
            leases[resource, unit].append(
                dict(
                    start=a,
                    end=b,
                    quantity=grant["attributes"]["quantity"],
                    evidence=[grant["event_id"], release["event_id"]],
                )
            )
    start = sole(groups["run.started"])
    snapshots = defaultdict(list)
    for row in groups["resource.capacity"]:
        a = row["attributes"]
        snapshots[a["resource_id"], a["unit"]].append(row)
    pools = {}
    keys = {(r, u) for r, u, _ in records} | set(snapshots)
    units = defaultdict(set)
    for resource, unit in keys:
        units[resource].add(unit)
    for resource, unit in sorted(keys):
        key = (resource, unit)
        snapshot = sole(snapshots[key])
        matched = leases[key]
        total = sum(r == resource and u == unit for r, u, _ in records)
        pool = dict(
            resource=resource,
            unit=unit,
            leases=matched,
            known=len(matched),
            requests=total,
            capacity=None,
            occupancy_ms=sum((i["end"] - i["start"]) * i["quantity"] for i in matched),
        )
        pools[key] = pool
        if (
            not snapshot
            or not start
            or len(units[resource]) != 1
            or snapshot["attributes"]["resource_kind"] != "renewable"
        ):
            continue
        at = events[snapshot["event_id"]]["at"]
        # Expiration is wall-clock-only. Join it to monotonic offsets only on
        # a clock declared exact and aligned in both records.
        if (
            at is None
            or snapshot["source"].get("uncertainty_ms") != 0
            or start["source"].get("uncertainty_ms") != 0
        ):
            continue
        origin = datetime.fromisoformat(start["timestamp"])
        stamped_at = (datetime.fromisoformat(snapshot["timestamp"]) - origin).total_seconds() * 1000
        until = (
            datetime.fromisoformat(snapshot["attributes"]["valid_to"]) - origin
        ).total_seconds() * 1000
        if not close(at, stamped_at) or until <= at:
            continue
        pool["capacity"] = dict(
            start=at,
            end=until,
            quantity=snapshot["attributes"]["capacity"],
            evidence=[snapshot["event_id"]],
        )
    return pools


def queue_diagnostics(groups, events, intervals, pools, union):
    kinds = ("resource.queued", "resource.acquired", "resource.cancelled", "resource.rejected")
    by_event = {row["event_id"]: row for kind in kinds for row in groups[kind]}
    queues = []
    for i in intervals:
        if i["kind"] != "queue":
            continue
        start, end = i["start"], i["end"]
        raw, terminal = [by_event.get(e) for e in i["evidence"]]
        a = raw["attributes"] if raw else {}
        matching_request = (
            raw
            and terminal
            and (
                raw.get("task_id") == terminal.get("task_id")
                and all(
                    a[key] == terminal["attributes"].get(key)
                    for key in ("resource_id", "unit", "quantity", "request_id")
                )
            )
        )
        pool = pools.get((a.get("resource_id"), a.get("unit")))
        capacity = pool["capacity"] if pool is not None else None
        evidence = list(i["evidence"])
        blocked = None
        if matching_request and capacity and capacity["start"] <= start <= end <= capacity["end"]:
            # Clip before integrating concurrent demand. This checks whether
            # *observed* leases leave enough of this resource for the request.
            changes = defaultdict(int, {start: 0, end: 0})
            evidence.extend(capacity["evidence"])
            for lease in pool["leases"]:
                left, right = max(start, lease["start"]), min(end, lease["end"])
                if left < right:
                    changes[left] += lease["quantity"]
                    changes[right] -= lease["quantity"]
                    evidence.extend(lease["evidence"])
            used, blocked, previous = 0, 0, start
            for t in sorted(changes):
                if used + a["quantity"] > capacity["quantity"]:
                    blocked += t - previous
                used += changes[t]
                previous = t
        overlap_pairs = []
        for active in intervals:
            if active["kind"] == "active" and active["task"] != i["task"]:
                left, right = max(start, active["start"]), min(end, active["end"])
                if left < right:
                    overlap_pairs.append((left, right))
                    evidence.extend(active["evidence"])
        queues.append(
            dict(
                task=i["task"],
                resource=a.get("resource_id"),
                terminal=events[i["evidence"][-1]]["kind"],
                waiting_ms=end - start,
                parallel_activity_ms=union(overlap_pairs),
                capacity_blocked_ms=blocked,
                evidence=list(dict.fromkeys(evidence)),
            )
        )
    return queues


def diagnose_schedule(groups, report, issues, union):
    events = {e["id"]: e for e in report["events"]}
    active = [i for i in report["intervals"] if i["kind"] == "active"]
    wall = report["wall_ms"]
    cp = critical_path(groups, events, active, issues, wall, union)
    pools = resource_pools(groups, events, wall)
    starts = by_task(groups["task.started"])
    ready = by_task(groups["task.ready"])
    readiness = []
    for task, rows in sorted(starts.items()):
        starts_at = [events[row["event_id"]] for row in rows]
        if any(e["at"] is None for e in starts_at):
            continue
        first = min(starts_at, key=lambda e: e["at"])
        releases = [events[row["event_id"]] for row in ready[task]]
        if any(e["at"] is None for e in releases):
            continue
        release = sole([e for e in releases if e["at"] <= first["at"]])
        if release:
            readiness.append(
                dict(
                    task=task,
                    delay_ms=first["at"] - release["at"],
                    evidence=[release["id"], first["id"]],
                )
            )
    waits = defaultdict(list)
    for i in report["intervals"]:
        if i["kind"] != "active":
            waits[i["kind"]].append(i)
    durations = [
        dict(
            kind=k,
            ms=union([(i["start"], i["end"]) for i in intervals]),
            evidence=list(dict.fromkeys(e for i in intervals for e in i["evidence"])),
        )
        for k, intervals in sorted(waits.items())
    ]
    full_decisions = [d for d in report["decisions"] if d["coverage"] == "complete"]
    positive_support = [
        d
        for d in full_decisions
        if d["mode"] == "randomized"
        and all(c["p"] is not None and c["p"] > 0 for c in d["actions"] if c["feasible"])
    ]
    return dict(
        critical_path=cp,
        pools=list(pools.values()),
        waits=durations,
        queues=queue_diagnostics(groups, events, report["intervals"], pools, union),
        ready=readiness,
        ready_total=len(starts),
        decisions=dict(
            total=len(report["decisions"]),
            complete=len(full_decisions),
            positive_support=len(positive_support),
        ),
    )
