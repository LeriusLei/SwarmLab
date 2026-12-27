from pathlib import Path

import pytest

from swarmlab.contract import load
from swarmlab.metrics import analyze, union
from swarmlab.scheduling import queue_diagnostics

DEMO = Path(__file__).resolve().parents[1] / "examples" / "demo.jsonl"


@pytest.fixture
def rows():
    return load(DEMO)


def test_demo_distinguishes_dependency_bound_and_unexplained_queue(rows):
    report = analyze(rows)
    diag = report["schedule"]
    assert report["wall_ms"] == 14000
    assert diag["critical_path"]["lower_bound_ms"] == 10000
    assert diag["critical_path"]["path"] == ["A", "C", "D"]
    by_task = {x["task"]: x for x in diag["critical_path"]["tasks"]}
    assert by_task["B"]["slack_ms"] == 1000
    pool = diag["pools"][0]
    assert pool["occupancy_ms"] == 3000
    assert pool["known"] == pool["requests"] == 2
    q = diag["queues"][0]
    assert (q["waiting_ms"], q["parallel_activity_ms"], q["capacity_blocked_ms"]) == (2000, 2000, 0)
    assert set(["e10", "e25", "e27", "e31", "e42"]) <= set(q["evidence"])
    assert diag["decisions"] == {"total": 1, "complete": 1, "positive_support": 1}


def test_gates_dont_promote_missing_context_to_numeric_bound(rows):
    rows[0]["attributes"]["dependency_capture"] = "partial"
    r = analyze(rows)["schedule"]
    assert r["critical_path"]["reason"] == "dependency_capture_incomplete"
    assert r["queues"][0]["waiting_ms"] == 2000
    r = analyze([e for e in rows if e["event_id"] != "e10"])["schedule"]
    assert r["critical_path"]["reason"] == "trace_incomplete"
    assert r["queues"][0]["capacity_blocked_ms"] is None


def test_conflicting_fs_lag_is_rejected(rows):
    edge = next(e for e in rows if e["event_id"] == "e7")
    edge["attributes"]["lag_ms"] = 1
    assert analyze(rows)["schedule"]["critical_path"]["reason"] == "observed_dependency_violation"


def test_half_open_queue_with_leases_and_partial_capacity():
    attrs = dict(resource_id="pool", request_id="q", unit="slot", quantity=2)
    groups = {
        "resource.queued": [dict(event_id="q", task_id="B", attributes=attrs)],
        "resource.acquired": [dict(event_id="g", task_id="B", attributes=attrs)],
        "resource.cancelled": [],
        "resource.rejected": [],
    }
    events = {"g": {"kind": "resource.acquired"}}
    intervals = [dict(task="B", kind="queue", start=1, end=6, evidence=["q", "g"])]
    pools = {
        ("pool", "slot"): dict(
            capacity=dict(start=0, end=6, quantity=3, evidence=["cap"]),
            leases=[
                dict(start=0, end=3, quantity=1, evidence=["left"]),
                dict(start=1, end=2, quantity=1, evidence=["overlap"]),
                dict(start=3, end=6, quantity=2, evidence=["right"]),
                dict(start=6, end=8, quantity=2, evidence=["after"]),
            ],
        )
    }
    q = queue_diagnostics(groups, events, intervals, pools, union)[0]
    assert q["capacity_blocked_ms"] == 4
    assert "after" not in q["evidence"]
    pools["pool", "slot"]["capacity"]["end"] = 5
    assert (
        queue_diagnostics(groups, events, intervals, pools, union)[0]["capacity_blocked_ms"] is None
    )
