from pathlib import Path
import base64
import hashlib
import re

from swarmlab.__main__ import render
from swarmlab.contract import load
from swarmlab.metrics import analyze
from swarmlab.review import summarize_concurrency

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def demo():
    return load(EXAMPLES / "demo.jsonl")


def test_step_area_and_peaks():
    report = analyze(demo())
    steps = report["concurrency"]
    assert steps == [[0, 1], [5000, 2], [7000, 0], [8000, 1], [12000, 0]]
    assert sum(n * (u - t) for (t, n), (u, _) in zip(steps, steps[1:])) == report["labor_ms"]


def test_one_instance_with_overlapping_intervals_and_switch():
    def span(actor, a, b, kind="active"):
        return dict(actor=actor, start=a, end=b, kind=kind)

    assert summarize_concurrency(
        [
            span("a", 0, 3),
            span("a", 1, 4),
            span("b", 4, 6),
            span("c", 0, 0),
            span("d", 1, 2, "queue"),
        ]
    ) == [[0, 1], [6, 0]]
    assert summarize_concurrency([]) == []


def test_anchor_and_related_records():
    report = analyze(demo())
    points = {p["rule"]: p for p in report["points"]}
    assert set(points) == {"queue", "usage", "retry", "quality"}
    assert points["queue"]["evidence"] == ["e27", "e31"]
    assert points["retry"]["anchor"] == "e41"
    assert set(points["retry"]["evidence"]) == {"e38", "e41", "e48", "e58"}
    assert report["decisions"][0]["actions"][0] == dict(id="send", p=0.75, feasible=True)
    assert all(p["anchor"] in p["evidence"] for p in points.values())


def test_unretried_request_and_incomplete_handoff():
    rows = [e for e in demo() if e["event_type"] not in ("retry.started", "handoff.accepted")]
    p = analyze(rows)["points"]
    assert any(x["rule"] == "request_failed" and x["anchor"] == "e38" for x in p)
    assert any(x["rule"] == "handoff" for x in p)
    assert not any(x["rule"] == "retry" for x in p)


def test_missing_usage_is_not_free():
    report = analyze(load(EXAMPLES / "dns-failure.jsonl"))
    assert report["known_tokens"] is None
    assert {p["rule"] for p in report["points"]} == {"usage", "request_failed"}


def test_report_csp_hash_and_escape():
    r = analyze(demo())
    r["run"] = "</script><script>alert(1)</script>"
    body = render([r])
    assert body.count("<script>") == 1
    script = re.search(r"<script>(.*?)</script>", body, re.S).group(1)
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert "'sha256-" + digest + "'" in body
    assert "innerHTML" not in script
