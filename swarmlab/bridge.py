"""OTLP envelopes and Phoenix REST export reader for marked synthetic events only."""

import json
import hashlib
from datetime import datetime
from .contract import stable, unique, reject_numbers, validate


def encode(rows, project, nonce):
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

    rows, digest = validate(rows)
    request = ExportTraceServiceRequest()
    rs = request.resource_spans.add()
    rs.resource.attributes.add(key="openinference.project.name").value.string_value = project
    spans = rs.scope_spans.add()
    spans.scope.name = "marow.synthetic"
    trace = hashlib.sha256((digest + nonce).encode()).digest()[:16]

    def ns(row):
        return round(datetime.fromisoformat(row["timestamp"]).timestamp() * 1000) * 1000000

    # One span per actual agent and one parent, splits payload by task membership.
    roots = [e for e in rows if e["event_type"] == "run.started"]
    if len(roots) != 1 or not any(e["event_type"] in ("run.completed", "run.failed") for e in rows):
        raise ValueError("terminal_run_required")
    actors = {
        e["agent_instance_id"]: (e["agent_id"], ns(e))
        for e in rows
        if e["event_type"] == "agent.started"
    }
    tasks = {
        e["task_id"]: e["agent_instance_id"]
        for e in rows
        if "task_id" in e and "agent_instance_id" in e
    }
    final = {
        e["agent_instance_id"]: ns(e)
        for e in rows
        if e["event_type"] in ("agent.completed", "agent.failed")
    }
    if actors.keys() != final.keys():
        raise ValueError("missing_agent_end")
    buckets = {actor: [] for actor in [None, *actors]}
    for e in rows:
        owner = e.get("agent_instance_id") or tasks.get(e.get("task_id"))
        if owner not in buckets:
            raise ValueError("unbound_actor")
        buckets[owner].append(e)

    def span_id(index):
        return hashlib.sha256(trace + index.to_bytes(8, "big")).digest()[:8]

    for i, (actor, items) in enumerate(buckets.items()):
        first, last = (actors[actor][1], final[actor]) if actor else (ns(roots[0]), ns(rows[-1]))
        if first > last:
            raise ValueError("invalid_span_order")
        span = spans.spans.add(
            trace_id=trace,
            span_id=span_id(i + 1),
            name=actors[actor][0] if actor else "run",
            kind=1,
            start_time_unix_nano=first,
            end_time_unix_nano=last,
        )
        if actor:
            span.parent_span_id = span_id(1)
        span.attributes.add(key="openinference.span.kind").value.string_value = (
            "AGENT" if actor else "CHAIN"
        )
        span.attributes.add(key="marow_record").value.string_value = stable(
            dict(format="marow.1", digest=digest, part=i, parts=len(buckets), events=items)
        )
    return request.SerializeToString(), len(buckets)


def decode(export):
    if not isinstance(export, dict) or export.get("next_cursor"):
        raise ValueError("single_complete_export_required")
    parts = {}
    expected = None
    for span in export.get("data", []):
        raw = span.get("attributes", {}).get("marow_record")
        if not isinstance(raw, str):
            raise ValueError("marow_record_missing")
        entry = json.loads(raw, object_pairs_hook=unique, parse_constant=reject_numbers)
        if entry.get("format") != "marow.1":
            raise ValueError("wrong_carrier_format")
        identity = (entry["digest"], entry["parts"])
        expected = expected or identity
        if identity != expected or entry["part"] in parts:
            raise ValueError("mixed_or_duplicate_parts")
        parts[entry["part"]] = entry["events"]
    if not expected or expected[1] != len(parts) or set(parts) != set(range(len(parts))):
        raise ValueError("incomplete_export")
    rows = [e for group in parts.values() for e in group]
    if not 0 < len(rows) <= 2000:
        raise ValueError("event_limit")
    ordered, digest = validate(rows)
    if digest != expected[0] or len(ordered) != len(rows):
        raise ValueError("export_digest_mismatch")
    return ordered
