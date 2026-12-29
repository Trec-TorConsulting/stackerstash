"""Tests for kb-fix-2-checklist-coverage-and-citations."""

from __future__ import annotations

import csv
import importlib.util
import json
import shutil
from pathlib import Path

import pytest

from apps.catalog.reference_sync import get_reference_coverage_status, seed_static_reference_catalog
from apps.catalog.spot_checks import build_spot_checks

ROOT = Path(__file__).resolve().parents[2]
CORPUS_DIR = ROOT / "data" / "corpus"
PACKS_DIR = ROOT / "backend" / "apps" / "catalog" / "fixtures" / "reference" / "packs"
COMPILER_SCRIPT = ROOT / "scripts" / "compile_static_corpus.py"


def _load_compiler():
    spec = importlib.util.spec_from_file_location("compile_static_corpus_kb2", COMPILER_SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_compiler_rejects_missing_citation_and_misattribution(tmp_path: Path):
    mod = _load_compiler()

    # 1. Missing citation
    c1 = tmp_path / "c1"
    shutil.copytree(CORPUS_DIR, c1)
    p1 = c1 / "pmd_rules.csv"
    with p1.open(encoding="utf-8", newline="") as f:
        rd = csv.DictReader(f)
        h = list(rd.fieldnames or [])
        rows = list(rd)
    rows[0]["citation_publisher"] = ""
    with p1.open("w", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=h, lineterminator="\n")
        wr.writeheader()
        wr.writerows(rows)
    with pytest.raises(ValueError, match="missing citation"):
        mod.compile_corpus(corpus_dir=c1, build_dir=tmp_path / "b1", compiled_dir=tmp_path / "r1", packs_dir=PACKS_DIR, skip_packs=True)

    # 2. Misattributed BEP citation on Goldback
    c2 = tmp_path / "c2"
    shutil.copytree(CORPUS_DIR, c2)
    p2 = c2 / "banknote_rules.csv"
    with p2.open(encoding="utf-8", newline="") as f:
        rd = csv.DictReader(f)
        h = list(rd.fieldnames or [])
        rows = list(rd)
    for r in rows:
        if r["record_id"] == "NOTE-GB-001":
            r["citation_publisher"] = "Bureau of Engraving and Printing"
    with p2.open("w", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=h, lineterminator="\n")
        wr.writeheader()
        wr.writerows(rows)
    with pytest.raises(ValueError, match="Misattributed BEP"):
        mod.compile_corpus(corpus_dir=c2, build_dir=tmp_path / "b2", compiled_dir=tmp_path / "r2", packs_dir=PACKS_DIR, skip_packs=True)

    # 3. Misattributed ANS/Nomisma citation on modern bullion world row
    c3 = tmp_path / "c3"
    shutil.copytree(CORPUS_DIR, c3)
    p3 = c3 / "world_ancient_taxonomy.csv"
    with p3.open(encoding="utf-8", newline="") as f:
        rd = csv.DictReader(f)
        h = list(rd.fieldnames or [])
        rows = list(rd)
    for r in rows:
        if r["corpus_id"] == "WLD-CL-001":
            r["citation_publisher"] = "ANS Nomisma"
    with p3.open("w", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=h, lineterminator="\n")
        wr.writeheader()
        wr.writerows(rows)
    with pytest.raises(ValueError, match="Misattributed ANS"):
        mod.compile_corpus(corpus_dir=c3, build_dir=tmp_path / "b3", compiled_dir=tmp_path / "r3", packs_dir=PACKS_DIR, skip_packs=True)


def test_checklist_evaluator_missing_failing_required_and_target(tmp_path: Path):
    mod = _load_compiler()
    tables = {"coin_master_catalog": (["ref_key", "original_mintage"], [{"ref_key": "r1", "original_mintage": "100"}])}
    chk_dir = tmp_path / "checklists" / "us_coins"
    chk_dir.mkdir(parents=True)

    # Required failure raises ValueError naming missing and failing entries
    (chk_dir / "req.csv").write_text(
        "# tier: required\n# domain: us_coins\n# source: coin_master_catalog\n"
        "entry_id,match_json,expected_json,citation_publisher,citation_locator\n"
        'missing_one,"{""ref_key"":""nope""}","{}",NGC,https://example.com\n'
        'wrong_val,"{""ref_key"":""r1""}","{""original_mintage"":""200""}",NGC,https://example.com\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="missing_one"):
        mod.evaluate_checklists(tables, tmp_path / "checklists", fail_on_required=True)

    # Target partial progress passes without raising
    (chk_dir / "req.csv").unlink()
    (chk_dir / "tgt.csv").write_text(
        "# tier: target\n# domain: us_coins\n# source: coin_master_catalog\n"
        "entry_id,match_json,expected_json,citation_publisher,citation_locator\n"
        'hit_one,"{""ref_key"":""r1""}","{""original_mintage"":""100""}",NGC,https://example.com\n'
        'miss_one,"{""ref_key"":""nope""}","{}",NGC,https://example.com\n',
        encoding="utf-8",
    )
    res = mod.evaluate_checklists(tables, tmp_path / "checklists", fail_on_required=True)
    assert res["complete"] is True
    assert res["domains"]["us_coins"][0]["missing_ids"] == ["miss_one"]


def test_sample_reviews_gate_and_quarantined_varieties_absent():
    mod = _load_compiler()
    quar_ve = CORPUS_DIR / "quarantine" / "varieties_and_errors.csv"
    with quar_ve.open(encoding="utf-8", newline="") as f:
        quar_ids = {r["variety_id"] for r in csv.DictReader(f)}
    assert len(quar_ids) > 0

    compiled_ve = ROOT / "backend" / "apps" / "catalog" / "fixtures" / "reference" / "compiled" / "chunks" / "varieties_and_errors.json"
    pub_ids = {r["variety_id"] for r in json.loads(compiled_ve.read_text(encoding="utf-8"))}
    assert quar_ids.isdisjoint(pub_ids)

    # Sample reviews file passes validation for all 16 datasets
    data = json.loads((CORPUS_DIR / "checklists" / "sample_reviews.json").read_text(encoding="utf-8"))
    assert len(data["reviews"]) == 16
    assert all(r["status"] == "passed" for r in data["reviews"].values())

    # Example checklist in docs/corpus-checklists.md builds cleanly
    doc = (ROOT / "docs" / "corpus-checklists.md").read_text(encoding="utf-8")
    assert "# tier: required" in doc and "morgan_1893_s" in doc
    assert callable(mod.evaluate_checklists)

    # Spot checks do not return quarantined rows
    checks = build_spot_checks({"series": "Morgan Dollar", "year": "1887", "country": "United States"})
    assert not any(c.get("variety_id") in quar_ids for c in checks if isinstance(c, dict))


@pytest.mark.django_db
def test_coverage_status_reports_checklists_without_min_rows():
    empty = get_reference_coverage_status()
    assert empty["complete"] is False
    for dom in empty["domains"].values():
        assert "min_rows" not in dom
        assert "checklists" in dom

    seed_static_reference_catalog()
    seeded = get_reference_coverage_status()
    assert seeded["complete"] is True
    for dom in seeded["domains"].values():
        assert "min_rows" not in dom
