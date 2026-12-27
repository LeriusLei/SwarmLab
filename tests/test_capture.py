import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from swarmlab.capture import Capture


def test_concurrent_capture(tmp_path):
    recorder = Capture()

    def worker(i):
        with recorder.task(i) as usage:
            usage.tokens(123, 4)

    roots = [recorder.ready() for _ in range(1000)]
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(worker, reversed(roots)))
    child = recorder.ready(roots)
    with pytest.raises(RuntimeError), recorder.task(child):
        raise RuntimeError("private details")
    target = tmp_path / "trace.json"
    recorder.export(target)
    with pytest.raises(FileExistsError):
        recorder.export(target)
    raw = target.read_text()
    assert "private" not in raw
    version, rows = json.loads(raw)
    assert version == 1 and len(rows) == 1001
    assert rows[-1][0] == roots and rows[-1][4:] == [1, None, None]
    for row in rows[:-1]:
        assert row[1] <= row[2] <= row[3] <= rows[-1][1]
        assert row[4:] == [0, 123, 4]


def test_capture_rejects_invalid_lifecycle(tmp_path):
    recorder = Capture()
    key = recorder.ready()
    with pytest.raises(ValueError):
        recorder.export(tmp_path / "pending")
    for ids in [[key], [True], [-1], ["private"]]:
        with pytest.raises(ValueError):
            recorder.ready(ids)
    with recorder.task(key) as usage:
        with pytest.raises(ValueError):
            usage.tokens("secret", 0)
        usage.tokens(0, 0)
        with pytest.raises(ValueError):
            usage.tokens(0, 1)
    with pytest.raises(ValueError):
        recorder.ready([key, key])
    with pytest.raises(ValueError), recorder.task(key):
        pass
