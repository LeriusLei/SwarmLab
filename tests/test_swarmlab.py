import random
from copy import deepcopy
from pathlib import Path
import pytest
from swarmlab.contract import load
from swarmlab.metrics import analyze, union
from swarmlab.__main__ import render
from deepseek_smoke import run

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def rows():
    return load(ROOT / "examples" / "demo.jsonl")


def test_intervals(rows):
    r = analyze(rows)
    assert (r["wall_ms"], r["labor_ms"], r["active_ms"], r["waiting_ms"]) == (
        14000,
        13000,
        11000,
        3000,
    )
    assert (r["tasks"], r["attempts"]) == (4, 5)
    assert r["edges"] == [["A", "B", "e6"], ["A", "C", "e7"], ["B", "D", "e8"], ["C", "D", "e9"]]
    assert r["retries"][0]["technical_ms"] == 2000
    assert r["handoffs"][0]["after_ack_ms"] == 1800
    assert r["handoffs"][0]["received_ms"] == 100
    assert r["quality"] == "unknown" and r["outcome"] == "success"
    assert (r["known_tokens"], r["usage_covered"], r["model_calls"], r["billed_covered"]) == (
        120,
        1,
        2,
        0,
    )
    assert r["charges"] == {"estimated USD": "0.004"}


def test_idempotent(rows):
    old = analyze(rows)
    random.Random(21).shuffle(rows)
    assert analyze(rows) == old
    twice = analyze(rows + rows)
    assert twice == dict(old, duplicates=71)


def test_partial(rows):
    r = analyze([x for x in rows if x["event_id"] not in ("e27", "e28", "e70")])
    assert r["wall_ms"] is None and "sequence_gap" in r["issues"]
    assert all(i["kind"] != "queue" for i in r["intervals"])
    assert r["handoffs"][0]["received_ms"] is None
    assert r["handoffs"][0]["total_ms"] == 2000


def test_unknown_clock(rows):
    rows[30]["source"]["clock_id"] = "other"
    del rows[30]["source"]["uncertainty_ms"]
    r = analyze(rows)
    assert "clock_or_pair_unknown" in r["issues"]
    assert r["waiting_ms"] == 1000


def test_late(rows):
    event = deepcopy(rows[68])
    event.update(event_id="later", source=dict(event["source"], session_id="s2", seq=1))
    del event["task_id"]
    del event["attributes"]["artifact_version_id"]
    before = analyze(rows)
    after = analyze(rows + [event])
    assert (
        before["quality"] == "unknown"
        and after["quality"] == "pass"
        and before["digest"] != after["digest"]
    )
    assert analyze(rows) == before


@pytest.mark.parametrize(
    "change",
    [
        {"synthetic": False},
        {"prompt": "private"},
        {"project_id": "wrong"},
        {"run_id": "mixed"},
        {"agent_id": "sk-" + "A" * 30},
        {"status": "z"},
    ],
)
def test_input_gate(rows, change):
    rows[1].update(change)
    with pytest.raises(ValueError):
        analyze(rows)


def test_conflicting_event(rows):
    with pytest.raises(ValueError, match="event_id_conflict"):
        analyze(rows + [dict(rows[0], status="unknown")])


def test_decision(rows):
    a = rows[29]["attributes"]
    a["randomization_probability"] = 0.5
    with pytest.raises(ValueError, match="invalid_probability"):
        analyze(rows)


def test_bill_conflict(rows):
    charge = deepcopy(rows[54])
    charge.update(event_id="other", source=dict(charge["source"], seq=72))
    assert analyze(rows + [charge])["charges"] == {"estimated USD": "0.004"}
    charge["attributes"]["amount"] = "100"
    with pytest.raises(ValueError, match="charge_conflict"):
        analyze(rows + [charge])


def test_cycle(rows):
    rows[5]["attributes"]["predecessor_task_id"] = "D"
    assert "dependency_cycle" in analyze(rows)["issues"]


def test_bad_file(tmp_path):
    p = tmp_path / "a.jsonl"
    for text in ['{"a":1,"a":2}', '{"a":NaN}', "x" * 2097153, ""]:
        p.write_text(text)
        with pytest.raises(ValueError):
            load(p)


def test_report(rows):
    report = render([analyze(rows)])
    assert "e27" in report and "default-src" in report and "toy_price" not in report
    assert 'src="https' not in report and "@@" not in report


@pytest.mark.parametrize("fail", [True, False])
def test_smoke_offline(tmp_path, fail):
    def fake(key, prompt):
        return (
            (None, {}, "http_429")
            if fail
            else (
                "12" if "Compute" in prompt else "YES",
                {"input_tokens": 3, "output_tokens": 1},
                None,
            )
        )

    assert run("secret_marker", tmp_path, fake) == (not fail)
    p = next(tmp_path.glob("*.jsonl"))
    assert "secret_marker" not in p.read_text() and "Compute" not in p.read_text()
    r = analyze(load(p))
    assert r["model_calls"] == (1 if fail else 2)
    assert r["quality"] == ("unknown" if fail else "pass")


def test_union():
    assert union([(2, 5), (3, 4), (5, 7), (1, 4)]) == 6
