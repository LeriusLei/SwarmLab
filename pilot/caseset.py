import json
import random
import hashlib
from pathlib import Path
from datetime import datetime, timedelta, timezone
from swarmlab.contract import stable, validate

HERE = Path(__file__).parent
BASE = datetime(2026, 1, 1, tzinfo=timezone.utc)


def stamp(ms):
    return (
        (BASE + timedelta(milliseconds=ms))
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def event(etype, ms, task_id=None, **attrs):
    row = dict(
        event_type=etype,
        timestamp=stamp(ms),
        attributes=attrs,
        synthetic=True,
        schema_version="1.0.0",
        workspace_id="lab",
        project_id="comparison",
        status="observed",
    )
    if task_id:
        row["task_id"] = task_id
    return row


def spans():
    items = []
    for i, (start, stop) in enumerate(((0, 3000), (5000, 7000))):
        row = event("span.observed", start, kind="agent", end_time=stamp(stop), dialect="otel")
        row.update(trace_id="1" * 32, span_id=str(i + 1) * 16)
        items.append(row)
    return items


def fixture(label):
    rows = spans()
    if label in ["queue", "dependency", "both", "clock"]:
        if label in ["dependency", "both"]:
            rows.extend(
                [
                    event("task.created", 0, "X", task_type="prior"),
                    event("task.completed", 5000, "X", outcome="success") | dict(attempt_id="X1"),
                    event(
                        "dependency.declared",
                        0,
                        dependency_source="declared",
                        dependency_type="FS",
                        lag_ms=0,
                        predecessor_task_id="X",
                        successor_task_id="B",
                    ),
                    event("task.waiting", 3000, "B", wait_id="w", reason="dependency"),
                    event("task.resumed", 5000, "B", wait_id="w", reason="dependency"),
                ]
            )
        rows.extend(
            [
                event("task.created", 0, "B", task_type="work"),
                event("task.ready", 5000 if label in ["both", "dependency"] else 3000, "B"),
            ]
        )
        res = dict(request_id="q", resource_id="slot", quantity=1, unit="slot")
        if label != "dependency":
            rows.extend(
                [
                    event("resource.requested", 3000, "B", **res),
                    event("resource.queued", 3000, "B", **res),
                ]
            )
        rows.append(event("resource.acquired", 5000, "B", **res))
    if label == "receipt":
        rows.extend(
            event("handoff." + k, t, handoff_id="h1", artifact_version_id="a1")
            for k, t in [("sent", 3000), ("received", 3100), ("accepted", 3200)]
        )
    if label == "charge":
        for t in [3000, 3100]:
            rows.append(
                event(
                    "cost.recorded",
                    t,
                    charge_id="c1",
                    call_id="m",
                    basis="estimated",
                    pricing_version="p1",
                    category="model",
                    currency="USD",
                    amount="0.004",
                )
            )
    if label == "policy":
        rows.append(
            event(
                "scheduler.decision",
                4000,
                decision_id="d1",
                selected_action="send",
                policy_name="p",
                policy_version="v1",
                decision_time=stamp(4000),
                logging_mode="unknown",
                set_coverage="unknown",
            )
        )
    if label == "late":
        rows.append(
            event(
                "evaluation.recorded",
                8000,
                evaluation_id="v1",
                evaluator_version="v1",
                rubric_version="r",
                outcome="pass",
                evaluator_type="test",
            )
        )
    return rows


def make(label, level, case):
    data = (
        spans()
        if level == "spans"
        else [event("run.started", 0, framework="mock")]
        + fixture(label)
        + [event("run.completed", 7000, outcome="success")]
    )
    data.sort(key=lambda r: r["timestamp"])
    for j, row in enumerate(data, 1):
        row.update(
            run_id=case,
            event_id="e" + str(j),
            source=dict(
                kind="sdk",
                session_id="s",
                adapter_version="v1",
                producer_id="p",
                seq=j,
                clock_id="c",
            ),
        )
        if label == "clock" and row["event_type"] == "resource.acquired":
            row["source"].update(clock_id="other", producer_id="other", seq=1)
    validate(data)
    return data


def freeze():
    # Ground truth stays outside inputs. Evaluation only reads labels after prediction.
    targets = {
        "queue": "queue:2000",
        "dependency": "dependency:2000",
        "both": "dependency+queue:2000",
        "clock": "unknown",
        "receipt": "ack_only",
        "charge": "USD:0.004",
        "policy": "insufficient",
        "quality": "unknown",
        "late": "pass",
    }
    questions = {
        "receipt": "adoption",
        "charge": "estimate",
        "policy": "support",
        "quality": "quality",
        "late": "quality",
    }
    ids = list(targets)
    rng = random.Random(417)
    rng.shuffle(ids)
    folder = HERE / "cases"
    folder.mkdir(exist_ok=True)
    manifest = []
    answers = {}
    for label in ids:
        case = "case" + str(rng.randrange(10000, 99999))
        q = questions.get(label, "wait")
        for level in ["spans", "enhanced"]:
            content = stable(dict(question=q, events=make(label, level, case))) + "\n"
            name = f"{case}-{level}.json"
            (folder / name).write_bytes(content.encode())
            manifest.append(
                dict(
                    case=case,
                    level=level,
                    name=name,
                    sha256=hashlib.sha256(content.encode()).hexdigest(),
                )
            )
            answers[name] = targets[label] if level == "enhanced" else "unknown"
    rng.shuffle(manifest)
    for name, obj in [("manifest", manifest), ("answers", answers)]:
        (HERE / (name + ".json")).write_text(json.dumps(obj, indent=2), encoding="utf8")
    print("frozen", len(manifest))


if __name__ == "__main__":
    freeze()
