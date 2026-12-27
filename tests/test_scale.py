import json
from zipfile import ZipFile

import pytest

from swarmlab import scale


def test_review_capacity_and_loss():
    items = [
        dict(proposal=0, score=7, noise=50, bytes=1024, end_ms=5),
        dict(proposal=1, score=9, noise=0, bytes=1024, end_ms=6),
        dict(proposal=2, score=12, noise=0, bytes=1024, end_ms=7),
    ]
    for arm, regret in [("hub", 0), ("pool", 0), ("exact", 0), ("proxy", 2)]:
        summary, rows = scale.simulate(items, arm, 2, 2, [1, 100])
        assert summary["final_regret"] == regret
        assert summary["deadlines"][0] == dict(deadline_ms=1, represented=0, regret=None)
        assert summary["deadlines"][1]["represented"] == len(items)
        assert sum(r["bytes"] for r in rows) == summary["bytes"]
        for reviewer in (0, 1):
            track = [r for r in rows if r["slot"] == reviewer]
            assert all(a["end_ms"] <= b["start_ms"] for a, b in zip(track, track[1:]))


def test_replay_and_integrity(tmp_path):
    doc = scale.plan(dict(scale.DEFAULTS, sizes=[16], seeds=[3]))
    protocol = tmp_path / "design.json"
    protocol.write_bytes(scale.pack(doc))
    record = tmp_path / "result.zip"
    stamp = scale.digest(doc)
    with pytest.raises(ValueError, match="digest"):
        scale.create(protocol, "0" * 64, record)
    scale.create(protocol, stamp, record)
    assert len(scale.verify(record, stamp)["rows"]) == 4
    altered = tmp_path / "altered.zip"
    with ZipFile(record) as good, ZipFile(altered, "w") as bad:
        for name in good.namelist():
            data = good.read(name)
            if name == "results.json":
                scores = json.loads(data)
                scores[0]["finish_ms"] = 0
                data = scale.pack(scores)
            bad.writestr(name, data)
    with pytest.raises(ValueError, match="replay mismatch"):
        scale.verify(altered, stamp)
