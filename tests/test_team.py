import json
import pytest
from swarmlab import team, cohort, lab
from swarmlab.contract import load
from swarmlab.metrics import analyze


def test_score():
    assert team.score("DBCEA") == 24
    assert team.score("DBAEC") == 55
    with pytest.raises(ValueError):
        team.score("ABCDEZ")
    assert not team.valid("AAABC")


@pytest.fixture
def graph():
    pytest.importorskip("langgraph.graph")


def test_baseline(graph, tmp_path):
    target = tmp_path / "local"
    assert team.run(target, 1)["selection_loss"] == 0
    assert "coverage_unknown" not in analyze(load(target / "events.jsonl"))["issues"]
    with pytest.raises(FileExistsError):
        team.run(target, 1)
    with pytest.raises(ValueError, match="duplicate_run"):
        cohort.aggregate([target, target])
    result = team.verify(target)
    result["best"] = 0
    (target / "result.json").write_bytes(lab.pack(result))
    cfg = json.loads((target / "plan.json").read_bytes())
    (target / "SHA256").write_text(lab.digest([cfg, load(target / "events.jsonl"), result]))
    with pytest.raises(ValueError, match="score_mismatch"):
        team.verify(target)


def test_rejected_choice(graph, tmp_path):
    calls = []

    def invoke(secret, prompt):
        calls.append(prompt)
        if "Select" in prompt:
            return "DBCEA", {}, None
        if "processing time p." in prompt:
            return "not-an-order", {}, None
        return "ABCDE", {"input_tokens": 1, "output_tokens": 1}, None

    target = tmp_path / "bad"
    result = team.run(target, 2, "test-sensitive", invoke)
    assert len(calls) == 4 and "not-an-order" not in calls[-1]
    assert result["valid"] == 2 and result["unique"] == 1 and result["selection_loss"] is None
    for path in target.iterdir():
        assert (
            b"test-sensitive" not in path.read_bytes() and b"not-an-order" not in path.read_bytes()
        )
    assert cohort.aggregate([target])[2][0]["unscored"] == 1


def test_no_candidates(graph, tmp_path):
    target = tmp_path / "failed"
    result = team.run(target, 3, "mock", lambda *_: (None, {}, "http_500"))
    assert result["valid"] == 0
    runs, roles, groups = cohort.aggregate([target])
    assert len(roles) == 4 and runs[0]["requests"] == 3
    assert groups[0]["mean_optimality_loss_scored"] is None and runs[0]["known_tokens"] is None
