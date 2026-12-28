from __future__ import annotations

import json
from pathlib import Path

import pytest

from apps.catalog.models import CollectionItem
from apps.catalog.serial_rules import GEIGER_MISSING_SERIAL_WARNING
from apps.vision.api import attach_api_first_identify_metadata
from apps.vision.barcode_parser import parse_slab_barcode


@pytest.mark.django_db
def test_check_duplicate_item_endpoint_handles_normalized_serial_cert_and_card_scope(
    api_client, user_a
):
    _, workspace, token = user_a
    auth = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    bar = CollectionItem.objects.create(
        workspace=workspace,
        title="Geiger Edelmetalle 100g Silver Bar",
        category=CollectionItem.Category.BAR,
        serial_number="",
        assay_serial="A1234567",
    )
    slab = CollectionItem.objects.create(
        workspace=workspace,
        title="2021 Wedge-Tailed Eagle",
        category=CollectionItem.Category.SLAB,
        grading_service=CollectionItem.GradingService.NGC,
        cert_number="6255905-034",
    )
    card = CollectionItem.objects.create(
        workspace=workspace,
        title="Charizard Holo",
        category=CollectionItem.Category.CARD,
        serial_number="025/100",
    )

    # Normalized serial match against assay_serial
    r1 = api_client.post(
        "/api/v1/catalog/items/check-duplicate",
        data=json.dumps({"serial_number": "a-123 4567", "category": "BAR"}),
        content_type="application/json",
        **auth,
    )
    assert r1.status_code == 200
    assert r1.json()["duplicate"] is True
    assert r1.json()["match"]["id"] == str(bar.id)
    assert r1.json()["match"]["matched_field"] == "serial_number"

    # Excluded item id suppresses self-match
    r_excl = api_client.post(
        "/api/v1/catalog/items/check-duplicate",
        data=json.dumps(
            {"serial_number": "A1234567", "category": "BAR", "exclude_item_id": str(bar.id)}
        ),
        content_type="application/json",
        **auth,
    )
    assert r_excl.status_code == 200
    assert r_excl.json()["duplicate"] is False
    assert r_excl.json()["match"] is None

    # Cert match (case-insensitive)
    r_cert = api_client.post(
        "/api/v1/catalog/items/check-duplicate",
        data=json.dumps({"cert_number": "6255905-034"}),
        content_type="application/json",
        **auth,
    )
    assert r_cert.status_code == 200
    assert r_cert.json()["match"]["id"] == str(slab.id)
    assert r_cert.json()["match"]["matched_field"] == "cert_number"

    # Card title scoping: different title is NOT a duplicate; same title IS
    r_card_diff = api_client.post(
        "/api/v1/catalog/items/check-duplicate",
        data=json.dumps(
            {"serial_number": "025/100", "category": "CARD", "title": "Blastoise Holo"}
        ),
        content_type="application/json",
        **auth,
    )
    assert r_card_diff.status_code == 200
    assert r_card_diff.json()["duplicate"] is False

    r_card_same = api_client.post(
        "/api/v1/catalog/items/check-duplicate",
        data=json.dumps(
            {"serial_number": "025/100", "category": "CARD", "title": "Charizard Holo"}
        ),
        content_type="application/json",
        **auth,
    )
    assert r_card_same.status_code == 200
    assert r_card_same.json()["match"]["id"] == str(card.id)


@pytest.mark.django_db
def test_attach_api_first_identify_metadata_covers_geiger_raw_coin_and_duplicate(user_a):
    _, workspace, _ = user_a
    existing = CollectionItem.objects.create(
        workspace=workspace,
        title="Existing Geiger Bar",
        category=CollectionItem.Category.BAR,
        serial_number="G9988776",
    )

    geiger_missing = attach_api_first_identify_metadata(
        {
            "candidate": {
                "title": "Geiger Edelmetalle 1 oz Silver Square",
                "category": "BAR",
                "mint_or_refiner": "Geiger Edelmetalle",
                "metal_type": "SILVER",
                "serial_number": "",
            }
        },
        workspace,
    )
    assert geiger_missing["recommended_shape_hint"] == "bar"
    assert geiger_missing["required_fields"] == ["serial_number"]
    assert GEIGER_MISSING_SERIAL_WARNING in geiger_missing["validation_warnings"]
    assert geiger_missing["duplicate_match"] is None

    geiger_dup = attach_api_first_identify_metadata(
        {
            "candidate": {
                "title": "Geiger Edelmetalle 1 oz Silver Square",
                "category": "BAR",
                "mint_or_refiner": "Geiger Edelmetalle",
                "metal_type": "SILVER",
                "serial_number": "g 9988776",
            }
        },
        workspace,
    )
    assert geiger_dup["required_fields"] == []
    assert geiger_dup["duplicate_match"]["id"] == str(existing.id)

    raw_coin = attach_api_first_identify_metadata(
        {
            "candidate": {
                "title": "1921 Morgan Silver Dollar",
                "category": "COIN",
                "grading_service": "PCGS",
                "grade": "",
                "cert_number": "",
            }
        },
        workspace,
    )
    assert raw_coin["recommended_shape_hint"] == "coin"
    assert raw_coin["required_fields"] == []


@pytest.mark.django_db
def test_parse_code_endpoint_and_parser_cover_all_formats(api_client, user_a):
    _, _, token = user_a
    auth = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    # Direct parser checks
    assert parse_slab_barcode("12345678.65/87654321")["grading_service"] == "PCGS"
    assert parse_slab_barcode("12345678.65/87654321")["grade"] == "65"
    assert parse_slab_barcode("https://www.ngccoin.com/certlookup/1234567-001/")["grading_service"] == "NGC"
    assert parse_slab_barcode("https://www.pmgnotes.com/certlookup/1234567-001/")["grading_service"] == "PMG"
    assert parse_slab_barcode("https://www.pcgs.com/banknote/cert/BN-4455")["grading_service"] == "PCGS_BANKNOTE"
    assert parse_slab_barcode("https://www.psacard.com/cert/11223344")["grading_service"] == "PSA"
    assert parse_slab_barcode("https://my.taggrading.com/card/TAG12345")["grading_service"] == "TAG"
    assert parse_slab_barcode("N1234567")["grading_service"] == "TAG"
    assert parse_slab_barcode("1234567-001", "PMG banknote")["grading_service"] == "PMG"
    assert parse_slab_barcode("1234567-001")["grading_service"] is None
    assert parse_slab_barcode("123456", "ANACS")["grading_service"] == "ANACS"
    assert parse_slab_barcode("12345678", "CGC")["grading_service"] == "CGC"
    assert parse_slab_barcode("12345678")["grading_service"] is None
    assert parse_slab_barcode("") is None
    assert parse_slab_barcode("XYZ123NONMATCH") is None

    # HTTP endpoint check
    resp = api_client.post(
        "/api/v1/vision/parse-code",
        data=json.dumps({"raw_code": "https://www.ngccoin.com/certlookup/6255905-034/", "context_hint": "SLAB"}),
        content_type="application/json",
        **auth,
    )
    assert resp.status_code == 200
    parsed = resp.json()["parsed"]
    assert parsed["grading_service"] == "NGC"
    assert parsed["cert_number"] == "6255905-034"
    assert parsed["barcode_format"] == "URL"


@pytest.mark.django_db
def test_verification_profiles_endpoint_matches_canonical_json(api_client, user_a):
    _, _, token = user_a
    auth = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    canonical_path = (
        Path(__file__).resolve().parents[1]
        / "apps"
        / "catalog"
        / "reference_data"
        / "acoustic_ping_profiles.json"
    )
    expected = json.loads(canonical_path.read_text(encoding="utf-8"))

    resp = api_client.get("/api/v1/catalog/reference/verification-profiles", **auth)
    assert resp.status_code == 200
    body = resp.json()
    assert body["schema_version"] == expected["schema_version"]
    assert body["profiles"] == expected["profiles"]
    assert body["alloy_sg"] == expected["alloy_sg"]
