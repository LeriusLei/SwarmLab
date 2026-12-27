import os
import subprocess
import sys
from pathlib import Path

import pytest

from swarmlab import runtime, studio, protocol


def create(reg):
    return reg.create(dict(agents=16, workers=1, seeds=[1], cases=["ft06"], primary_pct=25))


def test_folder_choice(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert runtime.study_folder(tmp_path) == tmp_path / ".swarmlab/studies"
    legacy = tmp_path / "out/studio"
    (legacy / ("1" * 16)).mkdir(parents=True)
    assert runtime.study_folder(tmp_path) == legacy
    assert runtime.study_folder(tmp_path, tmp_path / "other") == tmp_path / "other"


def test_single_server_and_restart(tmp_path):
    with studio.server(tmp_path) as app:
        item = create(app.registry)
        with pytest.raises(runtime.InUse):
            studio.server(tmp_path)
    with studio.server(tmp_path) as app:
        assert app.registry.listing()[0]["id"] == item["id"]


def test_recover_abandoned_process(tmp_path):
    base = studio.storage_path(tmp_path)
    reg = studio.Registry(base)
    item = create(reg)
    key, sha = item["id"], item["sha"]
    root = base / key
    marker = root / "running.lock"
    marker.write_text(str(os.getpid()))
    assert studio.Registry(base).listing()[0]["status"] == "locked"
    with pytest.raises(ValueError):
        runtime.recover(root, sha)
    marker.write_text("unknown")
    assert not runtime.abandoned(root)
    proc = subprocess.Popen([sys.executable, "-B", "-c", "pass"])
    assert proc.wait() == 0
    marker.write_text(str(proc.pid))
    reg = studio.Registry(base)
    assert reg.listing()[0]["status"] == "interrupted"
    with pytest.raises(ValueError):
        reg.start(key, sha)
    with pytest.raises(ValueError):
        reg.start(key, "wrong", recover=True)
    assert marker.exists()
    reg.start(key, sha, recover=True)
    reg.close()
    assert reg.completed(key)
    assert next(root.glob("abandoned-*.lock")).read_text() == str(proc.pid)
    assert protocol.verify_bundle(reg.archive(key), sha)["planned"] == 1
    assert studio.Registry(base).listing()[0]["status"] == "done"


def test_changed_environment_is_read_only(tmp_path, monkeypatch):
    reg = studio.Registry(tmp_path)
    item = create(reg)
    monkeypatch.setattr(os, "cpu_count", lambda: 99999)
    reg = studio.Registry(tmp_path)
    assert reg.listing()[0]["status"] == "incompatible"
    with pytest.raises(ValueError):
        reg.start(item["id"], item["sha"])


def test_corrupt_entry_does_not_hide_others(tmp_path):
    reg = studio.Registry(tmp_path)
    item = create(reg)
    (tmp_path / ("f" * 16)).touch()
    assert {r["status"] for r in studio.Registry(tmp_path).listing()} == {"invalid","frozen"}
    reg.close()
    with pytest.raises(ValueError):
        reg.start(item["id"], item["sha"])


def test_corrupt_release_diagnostics(tmp_path):
    checks = tmp_path / "SHA256SUMS.txt"
    checks.write_text("0" * 64 + "  RESEARCH.html\n")
    with pytest.raises(ValueError, match="Missing file"):
        runtime.verify_distribution(tmp_path)
    (tmp_path / "RESEARCH.html").write_text("changed")
    with pytest.raises(ValueError, match="Changed file"):
        runtime.verify_distribution(tmp_path)
    checks.write_text("0" * 64 + "  ../outside\n")
    with pytest.raises(ValueError, match="Invalid checksum"):
        runtime.verify_distribution(tmp_path)
