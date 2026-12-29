"""Tests for kb-foundation-5-offline-corpus-delivery."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def test_chunk_contract_and_size_budget(tmp_path):
    mod = _load_script("check_offline_chunk_contract")
    assert mod.check_contract() == []

    # Missing chunk fails contract check
    bad_contract = tmp_path / "contract.json"
    bad_contract.write_text(
        json.dumps({"core_gzip_budget_bytes": 100, "required_chunks": {"web": ["nonexistent_chunk"]}}),
        encoding="utf-8",
    )
    errs = mod.check_contract(contract_path=bad_contract, core_gzip_bytes=500)
    assert any("nonexistent_chunk" in e for e in errs)
    assert any("exceeds budget" in e for e in errs)


def test_delta_generation_application_and_tamper_rejection():
    mod = _load_script("generate_corpus_delta")
    old_chunks = {
        "issues": [
            {"issue_id": "A", "title": "Old A"},
            {"issue_id": "B", "title": "Delete Me"},
        ]
    }
    new_chunks = {
        "issues": [
            {"issue_id": "A", "title": "New A"},
            {"issue_id": "C", "title": "Added C"},
        ]
    }
    patch = mod.compute_corpus_delta("2026.12.01", "2026.12.29", old_chunks, new_chunks)
    assert mod.verify_delta_sha256(patch) is True
    applied = mod.apply_corpus_delta(old_chunks, patch)
    assert applied == new_chunks

    tampered = dict(patch, sha256="0" * 64)
    assert mod.verify_delta_sha256(tampered) is False
    with pytest.raises(ValueError, match="SHA-256"):
        mod.apply_corpus_delta(old_chunks, tampered)


@pytest.mark.django_db
def test_public_manifest_exposes_generalized_packs(client):
    resp = client.get("/api/corpus/manifest.json")
    assert resp.status_code == 200
    data = resp.json()
    assert "packs" in data
    pack_ids = {p["pack_id"] for p in data["packs"]}
    assert "core" in pack_ids
    assert "banknotes" in pack_ids
