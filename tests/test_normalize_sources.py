"""Tests for normalize_sources.py: header mapping, empty-row drop, id assignment, folder import."""
import csv
import importlib.util
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE_CSV = os.path.join(ROOT, "examples", "sanitized-input-sample.csv")


def _load_normalizer():
    spec = importlib.util.spec_from_file_location(
        "normalize_sources", os.path.join(ROOT, "scripts", "normalize_sources.py")
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


norm = _load_normalizer()


def _read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def test_sample_csv_normalizes(tmp_path):
    out = tmp_path / "out.csv"
    rc = norm.main([SAMPLE_CSV, "--out", str(out)])
    assert rc == 0
    rows = _read_csv(out)
    assert rows, "no rows written"
    with open(out, newline="", encoding="utf-8") as fh:
        header = next(csv.reader(fh))
    assert header == norm.CANONICAL
    for row in rows:
        assert row["source_id"].startswith("src_")
        assert row["verbatim"].strip()
        assert row["speaker_type"] in norm.VALID_SPEAKER


def test_fuzzy_headers_and_empty_drop(tmp_path):
    raw = tmp_path / "raw.csv"
    raw.write_text(
        "Review Text,Stars,Author\n"
        "\"double-books room 3 every single day\",2,Dana\n"
        ",5,Empty\n"
        "\"love the export, took 20 seconds\",5,Pat\n",
        encoding="utf-8",
    )
    out = tmp_path / "out.csv"
    norm.main([str(raw), "--out", str(out), "--source-type", "review", "--platform", "g2"])
    rows = _read_csv(out)
    assert len(rows) == 2  # empty-verbatim row dropped
    assert rows[0]["verbatim"].startswith("double-books")
    assert rows[0]["rating"] == "2"
    assert rows[0]["speaker_label"] == "Dana"
    assert rows[0]["source_type"] == "review"
    assert rows[0]["platform"] == "g2"


def test_folder_import(tmp_path):
    src = tmp_path / "transcripts"
    src.mkdir()
    (src / "call-1.txt").write_text("we churned the day they removed CSV export", encoding="utf-8")
    (src / "call-2.md").write_text("the setup took twenty minutes over coffee", encoding="utf-8")
    out = tmp_path / "out.csv"
    norm.main([str(src), "--out", str(out)])
    rows = _read_csv(out)
    assert len(rows) == 2
    assert all(r["source_type"] == "transcript" for r in rows)
    assert all(r["source_id"].startswith("src_") for r in rows)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
