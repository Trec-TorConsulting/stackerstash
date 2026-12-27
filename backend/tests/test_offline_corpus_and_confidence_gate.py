"""Tests for public immutable corpus CDN endpoints, ETag/304, traversal rejection, deltas, and confidence gate."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from apps.vision.confidence_gate import (
    LOCAL_CONFIDENCE_THRESHOLD,
    evaluate_confidence_gate,
    is_ocr_text_confident,
)

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))


def test_confidence_gate_rules():
    assert LOCAL_CONFIDENCE_THRESHOLD == 0.88

    # High confidence + complete coin fields -> LOCAL_PASS
    passed = evaluate_confidence_gate(
        local_confidence=0.92,
        category="COIN",
        candidate={"series": "Morgan Dollar", "year": "1881", "mint_mark": "S"},
    )
    assert passed["gate_decision"] == "LOCAL_PASS"
    assert passed["should_short_circuit"] is True
    assert passed["escalation_reasons"] == []

    # Low confidence -> escalates (never blind short-circuit)
    low = evaluate_confidence_gate(
        local_confidence=0.62,
        category="COIN",
        candidate={"series": "Morgan Dollar", "year": "1881", "mint_mark": "S"},
    )
    assert low["gate_decision"] == "ESCALATED_VISION"
    assert low["should_short_circuit"] is False
    assert "LOW_CONFIDENCE" in low["escalation_reasons"]

    # Missing year -> escalates even if confidence is high
    missing = evaluate_confidence_gate(
        local_confidence=0.95,
        category="COIN",
        candidate={"series": "Morgan Dollar", "mint_mark": "S"},
    )
    assert "MISSING_YEAR" in missing["escalation_reasons"]

    # BYOK guardrail: allow_ai_escalation=False -> DEFERRED_OFFLINE
    deferred = evaluate_confidence_gate(
        local_confidence=0.62,
        category="COIN",
        candidate={"series": "Morgan Dollar"},
        allow_ai_escalation=False,
    )
    assert deferred["gate_decision"] == "DEFERRED_OFFLINE"

    # Manual override: force_vision_ai=True
    forced = evaluate_confidence_gate(
        local_confidence=0.99,
        category="COIN",
        candidate={"series": "Morgan Dollar", "year": "1881", "mint_mark": "S"},
        force_vision_ai=True,
    )
    assert forced["gate_decision"] == "ESCALATED_VISION"
    assert forced["escalation_reasons"] == ["USER_FORCED_AI"]

    # OCR_TEXT confidence gate >= 0.70
    assert is_ocr_text_confident(0.70) is True
    assert is_ocr_text_confident(0.69) is False


def test_public_corpus_manifest_etag_304_and_traversal_rejection(client):
    r1 = client.get("/api/corpus/manifest.json")
    assert r1.status_code == 200
    assert "public" in r1["Cache-Control"]
    etag = r1["ETag"]
    assert etag

    # ETag 304 revalidation
    r304 = client.get("/api/corpus/manifest.json", HTTP_IF_NONE_MATCH=etag)
    assert r304.status_code == 304

    # Manifest exposes content-addressed immutable chunk URLs
    manifest = json.loads(r1.content.decode("utf-8"))
    chunks = manifest["chunks"]
    assert len(chunks) > 0
    first_name, first_meta = next(iter(chunks.items()))
    rc = client.get(first_meta["url"])
    assert rc.status_code == 200
    assert "immutable" in rc["Cache-Control"]

    # Path traversal rejected
    bad = client.get("/api/corpus/chunks/../../etc/passwd.deadbeef.json")
    assert bad.status_code == 404

    # Wrong hash rejected
    bad_hash = client.get(f"/api/corpus/chunks/{first_name}.0000000000000000.json")
    assert bad_hash.status_code == 404

    # Same-version delta returns empty verified patch
    ver = manifest["version"]
    rd = client.get(f"/api/corpus/deltas/{ver}..{ver}.json")
    assert rd.status_code == 200
    assert rd.json()["upserts"] == {}
    assert rd.json()["sha256"]

    # Compressed SQLite bundle served with immutable cache header
    sqlite_url = manifest["sqlite"]["url"]
    rs = client.get(sqlite_url)
    assert rs.status_code == 200
    assert "immutable" in rs["Cache-Control"]
    assert rs["Content-Type"] == "application/gzip"
    assert len(b"".join(rs.streaming_content)) > 1000


def test_delta_patch_generator_computes_upserts_and_deletes():
    from generate_corpus_delta import compute_delta

    old = {"coins": [{"id": "1", "name": "A"}, {"id": "2", "name": "B"}]}
    new = {"coins": [{"id": "1", "name": "A-mod"}, {"id": "3", "name": "C"}]}
    patch = compute_delta(old, new, from_version="v1", to_version="v2")
    assert patch["from_version"] == "v1"
    assert patch["to_version"] == "v2"
    assert len(patch["upserts"]["coins"]) == 2
    assert patch["deletes"]["coins"] == ["2"]
    assert len(patch["sha256"]) == 64


def test_identify_images_confidence_gate_integration(db, monkeypatch, user_a):
    from apps.vision import services as vision_services

    _user, workspace, _token = user_a

    # Minimal 1x1 PNG bytes
    import base64

    png_bytes = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    )
    images = [(png_bytes, "image/png")]

    monkeypatch.setattr(vision_services, "extract_text_from_images", lambda *a, **kw: "1881 S MORGAN DOLLAR ONE DOLLAR UNITED STATES")
    monkeypatch.setattr(
        vision_services,
        "parse_ocr_numismatic_hints",
        lambda *a, **kw: {
            "category": "COIN",
            "series": "Morgan Dollar",
            "year": "1881",
            "mint_mark": "S",
            "denomination": "$1",
            "has_usable_hints": True,
        },
    )
    monkeypatch.setattr(
        "apps.catalog.reference_catalog.match_static_reference",
        lambda *a, **kw: {
            "key": "morgan-1881-s",
            "confidence": 0.94,
            "candidate": {
                "category": "COIN",
                "title": "1881-S Morgan Dollar",
                "series": "Morgan Dollar",
                "year": "1881",
                "mint_mark": "S",
                "denomination": "$1",
                "ai_confidence": 0.94,
            },
            "specs": {},
        },
    )
    monkeypatch.setattr("apps.vision.cache.lookup_image_cache", lambda *a, **kw: None)

    # 1. High confidence + complete fields -> LOCAL_PASS
    res_pass = vision_services.identify_images(images, workspace)
    assert res_pass["provider_used"] == "LOCAL_CATALOG"
    assert res_pass["gate_decision"] == "LOCAL_PASS"
    assert res_pass["escalation_reasons"] == []

    # 2. Low confidence + allow_ai_escalation=False -> DEFERRED_OFFLINE
    monkeypatch.setattr(
        "apps.catalog.reference_catalog.match_static_reference",
        lambda *a, **kw: {
            "key": "morgan-1881-s",
            "confidence": 0.65,
            "candidate": {
                "category": "COIN",
                "title": "1881-S Morgan Dollar",
                "series": "Morgan Dollar",
                "year": "1881",
                "mint_mark": "S",
                "denomination": "$1",
                "ai_confidence": 0.65,
            },
            "specs": {},
        },
    )
    res_def = vision_services.identify_images(images, workspace, allow_ai_escalation=False)
    assert res_def["gate_decision"] == "DEFERRED_OFFLINE"
    assert "LOW_CONFIDENCE" in res_def["escalation_reasons"]
    assert res_def["quota_deferred"] is True

    # 3. OCR_TEXT below 0.70 rejected; force_vision_ai bypasses local pass
    ocr_calls = {"n": 0}

    def fake_ocr_fallback(**kw):
        ocr_calls["n"] += 1
        return {
            "job_id": "fake",
            "provider_used": "OCR_TEXT",
            "candidate": {"title": "1881-S Morgan Dollar", "ai_confidence": 0.65},
            "warning": None,
        }

    monkeypatch.setattr(vision_services, "_attempt_ocr_fallback", fake_ocr_fallback)
    monkeypatch.setattr(vision_services, "_identify_with_platform_gemini", lambda **kw: None)
    monkeypatch.setattr(vision_services, "_get_secret", lambda *a, **kw: None)
    res_ocr_reject = vision_services.identify_images(images, workspace, allow_ai_escalation=True)
    assert ocr_calls["n"] == 1
    assert res_ocr_reject["provider_used"] != "OCR_TEXT"

    # force_vision_ai skips LOCAL_PASS & OCR_TEXT completely
    ocr_calls["n"] = 0
    res_forced = vision_services.identify_images(images, workspace, force_vision_ai=True)
    assert ocr_calls["n"] == 0
    assert res_forced["provider_used"] != "LOCAL_CATALOG"
