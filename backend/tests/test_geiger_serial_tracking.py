import pytest

from apps.catalog.models import CollectionItem
from apps.catalog.serial_rules import (
    GEIGER_MISSING_SERIAL_WARNING,
    GEIGER_SERIAL_REQUIRED_ERROR,
    is_geiger_silver_bar,
    normalize_serial_for_compare,
)
from apps.vision.ocr import parse_ocr_numismatic_hints
from apps.vision.services import _normalize_candidate


def test_normalize_serial_for_compare():
    assert normalize_serial_for_compare("A 1234567") == "A1234567"
    assert normalize_serial_for_compare("a-123-4567") == "A1234567"
    assert normalize_serial_for_compare(None) == ""
    assert normalize_serial_for_compare("   ") == ""


def test_is_geiger_silver_bar():
    assert is_geiger_silver_bar(
        title="Geiger Edelmetalle 100g Silver Bar",
        metal_type="SILVER",
        category="BAR",
    )
    assert is_geiger_silver_bar(
        mint_or_refiner="Geiger Edelmetalle",
        title="1 oz Feinsilber Square",
        metal_type="NONE",
        category="BAR",
    )
    assert not is_geiger_silver_bar(
        title="Geiger Edelmetalle 1 oz Gold Bar",
        metal_type="GOLD",
        category="BAR",
    )
    assert not is_geiger_silver_bar(
        title="Geiger Edelmetalle 10 oz Copper Bar",
        metal_type="NONE",
        category="BAR",
    )
    assert not is_geiger_silver_bar(
        title="Geiger Silver Paper Note",
        metal_type="SILVER",
        category="PAPER",
    )
    assert not is_geiger_silver_bar(
        title="PAMP Suisse 1 oz Silver Bar",
        metal_type="SILVER",
        category="BAR",
    )


def test_ocr_extracts_geiger_bar_serial_without_paper_misclassification():
    raw = "GEIGER EDELMETALLE\nFEINSILBER .999\n100 G\nA 1234567"
    parsed = parse_ocr_numismatic_hints(raw)
    assert parsed["serial_number"] == "A1234567"
    assert parsed["category"] == "BAR"
    assert parsed["mint_or_refiner"] == "Geiger Edelmetalle"

    raw_compact = "GEIGER EDELMETALLE\nFINE SILVER\nB0098765"
    parsed_compact = parse_ocr_numismatic_hints(raw_compact)
    assert parsed_compact["serial_number"] == "B0098765"
    assert parsed_compact["category"] == "BAR"


def test_normalize_candidate_warns_when_geiger_silver_bar_missing_serial():
    cand = _normalize_candidate(
        {
            "title": "Geiger Edelmetalle 1 oz Silver Square",
            "category": "BAR",
            "mint_or_refiner": "Geiger Edelmetalle",
            "metal_type": "SILVER",
            "weight_value": 1.0,
            "weight_unit": "OZ_T",
            "purity": 0.999,
            "serial_number": "",
            "authenticity": {"warnings": []},
        }
    )
    assert GEIGER_MISSING_SERIAL_WARNING in cand["authenticity"]["warnings"]

    with_serial = _normalize_candidate(
        {
            "title": "Geiger Edelmetalle 1 oz Silver Square",
            "category": "BAR",
            "mint_or_refiner": "Geiger Edelmetalle",
            "metal_type": "SILVER",
            "weight_value": 1.0,
            "weight_unit": "OZ_T",
            "purity": 0.999,
            "serial_number": "A1234567",
            "authenticity": {"warnings": []},
        }
    )
    assert GEIGER_MISSING_SERIAL_WARNING not in with_serial.get("authenticity", {}).get("warnings", [])


@pytest.mark.django_db
def test_api_geiger_serial_required_on_scan_and_normalized_duplicate_check(
    api_client, user_a
):
    import json

    _, _, token = user_a
    auth_headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    # Camera scan without serial is rejected for Geiger Silver Bar
    resp = api_client.post(
        "/api/v1/catalog/items",
        data=json.dumps({
            "title": "Geiger Edelmetalle 1 oz Silver Square",
            "category": "BAR",
            "mint_or_refiner": "Geiger Edelmetalle",
            "metal_type": "SILVER",
            "weight_value": 1,
            "weight_unit": "OZ_T",
            "purity": 0.999,
            "intake_source": "CAMERA",
        }),
        content_type="application/json",
        **auth_headers,
    )
    assert resp.status_code == 400
    assert GEIGER_SERIAL_REQUIRED_ERROR in resp.json()["detail"]

    # Manual/CSV creation without serial stays backward-compatible
    manual = api_client.post(
        "/api/v1/catalog/items",
        data=json.dumps({
            "title": "Geiger Edelmetalle 10g Silver Bar",
            "category": "BAR",
            "mint_or_refiner": "Geiger Edelmetalle",
            "metal_type": "SILVER",
            "weight_value": 10,
            "weight_unit": "G",
            "purity": 0.999,
            "intake_source": "MANUAL",
        }),
        content_type="application/json",
        **auth_headers,
    )
    assert manual.status_code == 201

    # Camera scan WITH serial succeeds
    ok = api_client.post(
        "/api/v1/catalog/items",
        data=json.dumps({
            "title": "Geiger Edelmetalle 1 oz Silver Square",
            "category": "BAR",
            "mint_or_refiner": "Geiger Edelmetalle",
            "metal_type": "SILVER",
            "weight_value": 1,
            "weight_unit": "OZ_T",
            "purity": 0.999,
            "serial_number": "A 1234567",
            "intake_source": "CAMERA",
        }),
        content_type="application/json",
        **auth_headers,
    )
    assert ok.status_code == 201
    created_id = ok.json()["id"]

    # Duplicate serial differing only in whitespace/case/hyphen is blocked (409)
    dup = api_client.post(
        "/api/v1/catalog/items",
        data=json.dumps({
            "title": "Geiger Edelmetalle 1 oz Silver Square",
            "category": "BAR",
            "mint_or_refiner": "Geiger Edelmetalle",
            "metal_type": "SILVER",
            "weight_value": 1,
            "weight_unit": "OZ_T",
            "purity": 0.999,
            "serial_number": "a-1234567",
            "intake_source": "CAMERA",
        }),
        content_type="application/json",
        **auth_headers,
    )
    assert dup.status_code == 409

    # assay_serial duplicate also blocked (409)
    dup_assay = api_client.post(
        "/api/v1/catalog/items",
        data=json.dumps({
            "title": "Geiger Assay Duplicate",
            "category": "BAR",
            "mint_or_refiner": "Geiger Edelmetalle",
            "metal_type": "SILVER",
            "weight_value": 1,
            "weight_unit": "OZ_T",
            "purity": 0.999,
            "assay_serial": "A1234567",
            "intake_source": "UPLOAD",
        }),
        content_type="application/json",
        **auth_headers,
    )
    assert dup_assay.status_code == 409

    # Updating assay_serial on manual item mirrors to serial_number and checks dupes
    manual_id = manual.json()["id"]
    patch_dup = api_client.patch(
        f"/api/v1/catalog/items/{manual_id}",
        data=json.dumps({"assay_serial": "a-1234567"}),
        content_type="application/json",
        **auth_headers,
    )
    assert patch_dup.status_code == 409

    patch_ok = api_client.patch(
        f"/api/v1/catalog/items/{manual_id}",
        data=json.dumps({"assay_serial": "B 7654321"}),
        content_type="application/json",
        **auth_headers,
    )
    assert patch_ok.status_code == 200
    assert patch_ok.json()["serial_number"] == "B 7654321"
    assert CollectionItem.objects.filter(id=created_id).exists()
