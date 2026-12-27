"""Keep the frozen experiment, the live result table and the viewer in agreement."""

import hashlib
import http.client
import json
from pathlib import Path
import threading
from zipfile import ZipFile

import pytest
from swarmlab import lab, protocol, studio
from swarmlab.lab_report import project_bundle


def parse_projection(page):
    return json.JSONDecoder().raw_decode(page.split("const labData=", 1)[1])[0]


def check_projection(view, result):
    assert view["protocol"] == result["protocol"]
    assert len(view["pairs"]) == result["planned"]
    for pair, record in zip(view["pairs"], result["pairs"], strict=True):
        assert (pair["case"], pair["seed"], pair["first"]) == (
            record["case"],
            record["seed"],
            record["first"],
        )
        for key in ("fifo", "tail"):
            arm = pair[key]
            assert record["cap"] == arm["cost"] * view["primary_pct"] // 100
            seen = [value for work, value in arm["curve"] if work <= record["cap"]]
            assert (seen[-1] if seen else None) == record[key]
            # Compare actual committed work, including batches that did not improve.
            wave_work = {}
            for agent, wave, *_ in arm["rows"]:
                wave_work[wave] = wave_work.get(wave, 0) + pair["agents"][agent][1]
            spent = 0
            for work in wave_work.values():
                if spent + work > record["cap"]:
                    break
                spent += work
            assert spent == record[key + "_spent"]


@pytest.mark.parametrize("idx", [0, 1])
def test_portable_view_matches_archive_and_coverage(idx):
    path = studio.ROOT / studio.FROZEN[idx]
    views = parse_projection((studio.ROOT / "PAIRED.html").read_text("utf8"))
    view = views[idx]
    assert view["archive_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    with ZipFile(path) as z:
        check_projection(view, json.loads(z.read("primary.json")))
        doc = json.loads(z.read("protocol.json"))
    plan = doc["plan"]
    args = {k: plan[k] for k in ("agents", "workers", "cases", "seeds")}
    for cap in (1, 2, 3, 4, 25, 100):
        coverage = studio.preview(dict(args, primary_pct=cap))
        counts = {k: 0 for k in lab.POLICIES}
        joint = 0
        for p in view["pairs"]:
            present = []
            for k in counts:
                submitted = p[k]["curve"][0][0] <= p[k]["cost"] * cap // 100
                counts[k] += int(not submitted)
                present.append(submitted)
            joint += int(all(present))
        assert coverage["missing"] == counts
        assert coverage["both"] == joint
        assert (joint == coverage["planned"]) == (cap >= coverage["minimum_pct"])


def test_preview_is_nonexecuting_and_bounded(monkeypatch):
    config = dict(agents=16, workers=4, cases=["ft06", "ft10"], seeds=[0, 13, 33], primary_pct=1)

    def no_run(*args, **kwargs):
        pytest.fail("preview attempted to run a solver or write a study")

    for name in ("solve", "worker", "collect", "publish"):
        monkeypatch.setattr(lab, name, no_run)
    check = studio.preview(config)
    assert check["both"] == 0
    assert check["missing"] == {"fifo": 6, "tail": 6}
    pct = check["minimum_pct"]
    assert studio.preview(config | dict(primary_pct=pct))["both"] == 6
    assert studio.preview(config | dict(primary_pct=pct - 1))["both"] < 6
    for bad in (
        dict(workers=True),
        dict(cases=["bad"]),
        dict(primary_pct=0),
        dict(seeds=[1, 1]),
        dict(agents=8192),
    ):
        with pytest.raises(ValueError):
            studio.preview(config | bad)


def test_dynamic_report_from_verified_zip_and_change_detection(tmp_path):
    tmp_path = studio.storage_path(tmp_path)
    with studio.server(tmp_path) as app:
        reg = app.registry
        item = reg.create(dict(agents=16, workers=1, seeds=[1], cases=["ft06"], primary_pct=1))
        key = item["id"]
        report_url = f"/study-{key}.html?lang=en&theme=dark"
        download = f"/download/{key}.zip"

        def get(route):
            c = http.client.HTTPConnection(app.host, timeout=15)
            c.request("GET", route)
            res = c.getresponse()
            data = res.read()
            c.close()
            return res.status, data

        thread = threading.Thread(target=app.serve_forever, daemon=True)
        thread.start()
        try:
            assert get(report_url)[0] == 404
            assert get("/study-aaaaaaaaaaaaaaaa.html")[0] == 404
            reg.work(key, item["sha"])
            assert reg.completed(key)
            # A changed working copy must never be used as a substitute for the bundle.
            (tmp_path / key / "study" / "ft06-1.json.gz").write_bytes(b"invalid working copy")
            status, body = get(report_url)
            assert status == 200
            assert app.token.encode() not in body
            assert str(tmp_path).encode() not in body
            (view,) = parse_projection(body.decode("utf8"))
            assert view["study_id"] == key and view["primary_pct"] == 1
            assert view["protocol"] == item["sha"]
            check_projection(view, reg.completed(key)["result"])
            assert get(download) == (200, reg.archive(key).read_bytes())
            with pytest.raises(ValueError):
                project_bundle(reg.archive(key), expected="0" * 64)
            reg.archive(key).write_bytes(b"invalid zip")
            assert get(download)[0] == 409
            assert get(report_url)[0] == 409
            with pytest.raises(ValueError):
                project_bundle(reg.archive(key))
        finally:
            app.shutdown()
            thread.join()
