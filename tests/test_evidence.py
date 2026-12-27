import csv
import gzip
from hashlib import sha256
import io
import json
from zipfile import ZipFile

import pytest

from swarmlab.evidence import build, verify
from swarmlab.lab import collect, digest, metadata, pack


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    root = tmp_path_factory.mktemp("evidence") / "study"
    plan = metadata(["ft06"], [17], 8, 1, 2, 10)
    collect(root, plan)
    pair_path = root / "ft06-17.json.gz"
    pair = json.loads(gzip.decompress(pair_path.read_bytes()))["pair"]
    # A reproducible deadline fixture with valid sequential worker durations.
    # At 1 ms FIFO has committed two waves and tail has committed none.
    for run in pair["runs"]:
        step = 400_000 if run["policy"] == "fifo" else 2_000_000
        offset = step // 10
        commits = {0: 0}
        for index, wave in enumerate(run["waves"]):
            now = index * step
            previous_commit = wave["commit"]
            wave.update(chosen=now + offset, commit=now + step)
            row = wave["rows"][0]
            row.update(
                ready=commits[row["ready"]],
                sent=now + 2 * offset,
                start=now + 3 * offset,
                end=now + 8 * offset,
                cpu=2 * offset,
            )
            commits[previous_commit] = wave["commit"]
    pair_path.write_bytes(gzip.compress(pack({"sha256": digest(pair), "pair": pair})))
    (root / "ft06-17-1.start").write_bytes(digest(plan).encode())
    (root / "unrelated.txt").write_text("Excluded from bundle.", encoding="utf-8")
    return root


def csv_rows(bundle, name):
    return list(csv.DictReader(io.StringIO(bundle.read(name).decode())))


def test_bundle_round_trip_preserves_missingness_and_attempts(tmp_path, study):
    first = tmp_path / "published.zip"
    second = tmp_path / "copy.zip"
    opts = {"fractions": [100], "deadlines_ms": [1, 1_000]}
    before = {path.name: path.read_bytes() for path in study.iterdir()}
    result = build(study, first, **opts)
    assert verify(first, deep=True) == result
    assert result["planned_pairs"] == 1
    assert result["uncommitted_attempts"] == 1
    assert {path.name: path.read_bytes() for path in study.iterdir()} == before
    build(study, second, **opts)
    assert first.read_bytes() == second.read_bytes()
    with ZipFile(first) as bundle:
        assert "study/ft06-17-1.start" in bundle.namelist()
        assert "study/unrelated.txt" not in bundle.namelist()
        paired = csv_rows(bundle, "paired.csv")
        assert len(paired) == 3
        cutoff = next(row for row in paired if row["mode"] == "deadline_ms" and row["cap"] == "1")
        assert cutoff["fifo_objective"]
        assert cutoff["tail_objective"] == cutoff["tail_minus_fifo"] == ""
        summary = csv_rows(bundle, "summary.csv")
        cutoff = next(
            row
            for row in summary
            if row["scope"] == "all" and row["mode"] == "deadline_ms" and row["cap"] == "1"
        )
        assert (
            cutoff["planned_pairs"],
            cutoff["fifo_only"],
            cutoff["neither_observed"],
            cutoff["both_observed"],
            cutoff["tail_wins"],
            cutoff["fifo_wins"],
        ) == ("1", "1", "0", "0", "0", "0")
        assert cutoff["mean_tail_minus_fifo_gap_pp"] == ""
        complete = next(
            row for row in summary if row["scope"] == "case" and row["mode"] == "evaluations_pct"
        )
        assert complete["case"] == "ft06"
        assert complete["both_observed"] == complete["ties"] == "1"
        assert complete["mean_tail_minus_fifo_gap_pp"] == "0.000000"


def test_rehashing_tampered_table_cannot_pass_reanalysis(tmp_path, study):
    output = tmp_path / "published.zip"
    build(study, output)
    with ZipFile(output) as bundle:
        content = {name: bundle.read(name) for name in bundle.namelist()}
    altered = content["summary.csv"] + b"bogus row\n"
    document = json.loads(content["manifest.json"])
    document["files"]["summary.csv"] = {
        "bytes": len(altered),
        "sha256": sha256(altered).hexdigest(),
    }
    content.update({"manifest.json": pack(document), "summary.csv": altered})
    tampered = tmp_path / "tampered.zip"
    with ZipFile(tampered, "w") as bundle:
        for name, data in content.items():
            bundle.writestr(name, data)
    with pytest.raises(ValueError, match="analysis_does_not_reproduce"):
        verify(tampered)


def test_incomplete_study_does_not_publish_and_output_is_never_overwritten(tmp_path, study):
    incomplete = tmp_path / "incomplete"
    incomplete.mkdir()
    (incomplete / "plan.json").write_bytes((study / "plan.json").read_bytes())
    output = tmp_path / "published.zip"
    with pytest.raises(FileNotFoundError):
        build(incomplete, output)
    assert not output.exists()
    output.write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        build(study, output)
    assert output.read_bytes() == b"keep"


def test_rejects_zip_path_outside_allowlist(tmp_path, study):
    output = tmp_path / "published.zip"
    build(study, output)
    with ZipFile(output, "a") as bundle:
        bundle.writestr("../unexpected.txt", b"text")
    with pytest.raises(ValueError, match="unexpected_entry"):
        verify(output)
