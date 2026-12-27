from copy import deepcopy
import gzip
import json
from pathlib import Path
import pytest

from swarmlab.jobshop import benchmarks, network, solve, witness
from swarmlab.lab import (
    archive,
    blocks,
    collect,
    decisions,
    digest,
    export,
    metadata,
    pack,
    publish,
    read_plan,
    verify_pair,
)
from swarmlab.lab_report import project
from swarmlab.__main__ import render


def make_plan():
    return metadata(["ft06"], [17, 29], 24, 2, 4, 20)


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    root = tmp_path_factory.mktemp("parent") / "lab"
    plan = make_plan()
    collect(root, plan)
    return root, plan, list(archive(root, True))


def test_network_and_candidate_streams(data):
    root, plan, pairs = data
    assert [p["runs"][0]["policy"] for p in pairs] == ["fifo", "tail"]
    assert pairs[0]["graph"] == network(17, 24, 4)
    for pair in pairs:
        assert len(pair["graph"]) == 24
        # Recompute candidates independently from parents and committed waves.
        done = set()
        for i, r in enumerate(decisions(pair, plan, True)):
            if i % 24 == 0:
                done = set()
                reserved = []
                wave = -1
            if r["wave"] != wave:
                done.update(reserved)
                reserved = []
                wave = r["wave"]
            ids = [
                x["id"]
                for x in pair["graph"]
                if set(x["parents"]) <= done and x["id"] not in done and x["id"] not in reserved
            ]
            assert ids == r["candidates"] and r["id"] in ids and r["greedy"] in ids
            assert r["options"] == len(ids)
            assert r["prob"] == pytest.approx(
                (0.8 if r["greedy"] == r["id"] else 0) + 0.2 / len(ids)
            )
            reserved.append(r["id"])
        assert i == 47


def test_resume_archive_export_and_no_overwrite(tmp_path, data):
    _, plan, pairs = data
    root = tmp_path / "lab"
    root.mkdir()
    publish(root / "plan.json", pack(dict(plan=plan, sha256=digest(plan))))
    first = pairs[0]
    key = "ft06-17"
    keep = root / (key + ".json.gz")
    publish(keep, gzip.compress(pack(dict(pair=first, sha256=digest(first)))))
    publish(root / f'{key}-{first["attempt"]}.start', digest(plan).encode())
    publish(root / "ft06-29-99.start", digest(plan).encode())
    stamp = keep.stat().st_mtime_ns
    with pytest.raises(FileNotFoundError):
        list(archive(root))
    collect(root, plan, True)
    collect(root, plan, True)
    assert keep.stat().st_mtime_ns == stamp and project(root)["incomplete"] == 1
    out = tmp_path / "dump.jsonl"
    export(root, out, True)
    assert len(out.read_text().splitlines()) == 96
    assert json.loads(out.read_text().splitlines()[0])["candidates"] == list(range(6))
    with pytest.raises(FileExistsError):
        export(root, out, False)
    with pytest.raises(ValueError, match="resume_plan"):
        collect(root, dict(plan, agents=48), True)
    keep.write_bytes(gzip.compress(pack(dict(pair=first, sha256="wrong"))))
    with pytest.raises(ValueError, match="checksum"):
        collect(root, plan, True)
    with pytest.raises(ValueError, match="checksum"):
        project(root)


@pytest.mark.parametrize(
    "field,value",
    [
        ("options", 0),
        ("ready", -3),
        ("id", 300),
        ("prob", 0.65),
        ("worker", 8),
        ("sent", -1),
        ("cpu", -1),
        ("solution", [1, "0" * 36]),
    ],
)
def test_tamper(data, field, value):
    _, plan, pairs = data
    pair = deepcopy(pairs[0])
    pair["runs"][0]["waves"][0]["rows"][0][field] = value
    with pytest.raises(ValueError):
        verify_pair(plan, benchmarks()["ft06"], next(blocks(plan)), pair)


def test_missing_wave_or_invalid_plan(data, tmp_path):
    _, plan, pairs = data
    pair = deepcopy(pairs[0])
    pair["runs"][0]["waves"].pop()
    with pytest.raises(ValueError, match="incomplete_graph"):
        verify_pair(plan, benchmarks()["ft06"], next(blocks(plan)), pair)
    changed = dict(plan, code="other")
    publish(tmp_path / "plan.json", pack(dict(plan=changed, sha256=digest(changed))))
    with pytest.raises(ValueError, match="mismatch"):
        read_plan(tmp_path)
    for args in [
        (["ft06"], [1, 1], 8, 2, 2, 0),
        (["fake"], [1], 8, 2, 2, 0),
        (["ft10"], [3], 16, 2, 3, 0),
        (["la16"], [3], 8, 3, 4, 101),
    ]:
        with pytest.raises(ValueError):
            metadata(*args)


def test_independent_witness_and_reference():
    for case in benchmarks().values():
        solution = solve(case["jobs"], network(10, 16, 4)[0], [])
        assert len(witness(case, solution)) == len(case["jobs"])
        with pytest.raises(ValueError, match="invalid_objective"):
            witness(case, [solution[0] + 1, solution[1]])


def test_projection_bounds_and_privacy(data):
    root, plan, pairs = data
    view = project(root)
    assert view["work"] == 2 * sum(x["work"] for pair in pairs for x in pair["graph"])
    for pair in view["pairs"]:
        for k in plan["policies"]:
            run = pair[k]
            assert run["busy"] + sum(run["idle"]) == plan["workers"] * run["wall"]
            assert min(run["idle"]) >= 0
            assert run["span"] <= run["bound"] <= run["wall"]
            assert all(a[0] < b[0] and b[1] < a[1] for a, b in zip(run["curve"], run["curve"][1:]))
        assert pair["fifo"]["curve"][-1][1] == pair["tail"]["curve"][-1][1]
    body = render([], [view])
    assert str(root) not in body and str(pairs[0]["attempt"]) not in body
    assert body.count("<script>") == 1 and "innerHTML" not in body
