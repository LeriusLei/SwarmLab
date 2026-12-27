import json
import http.client
import threading
from zipfile import ZipFile
import pytest
from swarmlab import protocol, studio, lab


def fixture(root, pct=25):
    return protocol.freeze(
        root, cases=["ft06"], seeds=[2, 3], agents=16, workers=1, primary_pct=pct
    )


def test_freeze_binding(tmp_path):
    tmp_path = studio.storage_path(tmp_path)
    root = tmp_path / "project"
    sha = fixture(root)
    with pytest.raises(FileExistsError):
        fixture(root)
    with pytest.raises(ValueError):
        protocol.run(root, "a" * 64)
    with pytest.raises(FileNotFoundError):
        protocol.analyze(root)
    doc = protocol.read(root, sha)
    doc["primary_pct"] = 75
    (root / "protocol.json").write_bytes(lab.pack(doc))
    with pytest.raises(ValueError):
        protocol.run(root, sha)
    assert not list((root / "study").glob("*.start"))


def test_frozen_bundle_and_resume(tmp_path):
    tmp_path = studio.storage_path(tmp_path)
    root = tmp_path / "project"
    sha = fixture(root, 1)
    (root / "running.lock").touch()
    with pytest.raises(FileExistsError):
        protocol.run(root, sha)
    (root / "running.lock").unlink()
    protocol.run(root, sha)
    protocol.run(root, sha)
    assert len(list((root / "study").glob("*.start"))) == 2
    path = tmp_path / "proof.zip"
    result = protocol.export(root, path, sha)
    assert result["both"] == 0 and result["mean_pp"] is None
    assert result == protocol.verify_bundle(path, sha, True)
    with pytest.raises(ValueError):
        protocol.verify_bundle(path, "3" * 64)
    other = tmp_path / "bad.zip"
    with ZipFile(path) as src, ZipFile(other, "w") as dst:
        for k in src.namelist():
            dst.writestr(k, b"{}" if k == "primary.json" else src.read(k))
    with pytest.raises(ValueError, match="primary_mismatch"):
        protocol.verify_bundle(other, sha)


def test_runner_security(tmp_path):
    with studio.server(tmp_path) as app:
        thread = threading.Thread(target=app.serve_forever, daemon=True)
        thread.start()
        try:
            data = dict(agents=16, workers=1, seeds=[1], cases=["ft06"], primary_pct=25)

            def post(payload, **extra):
                c = http.client.HTTPConnection(app.host, timeout=10)
                headers = {
                    "Origin": "http://" + app.host,
                    "X-Studio": app.token,
                    "Content-Type": "application/json",
                }
                c.request("POST", "/freeze", json.dumps(payload), headers | extra)
                res = c.getresponse()
                res.read()
                c.close()
                return res.status

            assert post(data, Origin="https://example.net") == 403
            assert post(data, Host="example.net") == 403
            assert post(data, **{"X-Studio": ""}) == 403
            for bad in (
                dict(path="../"),
                dict(workers=True),
                dict(seeds=[1] * 50),
                dict(cases=[".."]),
                dict(agents=100000),
            ):
                assert post(data | bad) == 400
            connection = http.client.HTTPConnection(app.host, timeout=5)
            connection.request("GET", "/studies")
            response = connection.getresponse()
            assert response.status == 403
            connection.close()
            assert not app.registry.listing()
            assert post(data) == 200
            assert studio.Registry(tmp_path).listing() == app.registry.listing()
        finally:
            app.shutdown()
            thread.join()
