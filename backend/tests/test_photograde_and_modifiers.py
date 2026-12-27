"""Tests for Photograde, numeric grade sorting, series-eligibility guardrails, Details suppression, and backfill."""

from __future__ import annotations

import json
from decimal import Decimal
from importlib import import_module
from pathlib import Path

import pytest
from django.apps import apps as django_apps

from apps.catalog.models import CollectionItem
from apps.catalog.reference_data.grading import (
    extract_grade_modifiers,
    parse_numeric_grade,
    validate_designation_for_series,
)
from apps.valuation.local_pricing import lookup_local_price
from apps.valuation.models import LocalPriceEntry

ROOT = Path(__file__).resolve().parents[2]


def _h(token: str, ws=None) -> dict[str, str]:
    h = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        h["HTTP_X_WORKSPACE_ID"] = str(ws)
    return h


def test_photograde_and_eligibility_corpora_mirrored():
    for fname in ("photograde_plates.json", "designation_eligibility.json"):
        canon = json.loads((ROOT / "data/corpus" / fname).read_text())
        be = json.loads((ROOT / "backend/apps/catalog/reference_data" / fname).read_text())
        web = json.loads((ROOT / "frontend/src/data" / fname).read_text())
        mob = json.loads((ROOT / "mobile/src/data" / fname).read_text())
        assert canon == be == web == mob


def test_composite_indexes_present_on_collection_item():
    names = {idx.name for idx in CollectionItem._meta.indexes}
    for expected in (
        "cat_item_ws_num_grade_idx",
        "cat_item_ws_strike_idx",
        "cat_item_ws_color_idx",
        "cat_item_ws_details_idx",
        "cat_item_ws_cac_idx",
        "cat_item_ws_grade_idx",
        "cat_item_ws_est_grade_idx",
    ):
        assert expected in names


def test_parse_numeric_grade_and_extract_modifiers():
    assert parse_numeric_grade("MS64+") == Decimal("64.0")
    assert parse_numeric_grade("AU-58") == Decimal("58.0")
    assert parse_numeric_grade("Choice BU") == Decimal("63.0")
    assert parse_numeric_grade("G-4") == Decimal("4.0")
    assert parse_numeric_grade("UNC Details - Cleaned") is None
    assert parse_numeric_grade("PSA 10", category="CARD") == Decimal("10.0")
    assert parse_numeric_grade("9.5", category="CARD") == Decimal("9.5")

    parsed = extract_grade_modifiers("UNC Details - Cleaned", "PCGS OGH")
    assert parsed["numeric_grade"] is None
    assert parsed["is_details_grade"] is True
    assert parsed["details_reason"] == "CLEANED"
    assert parsed["surface_problems"] == ["CLEANED"]
    assert parsed["slab_generation"] == "PCGS_OGH"


def test_validate_designation_for_series_rules():
    validate_designation_for_series("Franklin Half Dollar", "FBL", "NONE")
    validate_designation_for_series("Mercury Dime", "FB", "NONE")
    validate_designation_for_series("Lincoln Wheat Cent", "NONE", "RD")

    with pytest.raises(ValueError, match="Mercury/Roosevelt Dimes"):
        validate_designation_for_series("Lincoln Wheat Cent", "FB", "NONE")

    with pytest.raises(ValueError, match="Copper/bronze"):
        validate_designation_for_series("Morgan Dollar", "NONE", "RD")


@pytest.mark.django_db
def test_backfill_migration_parses_without_mutating_grade_text(user_a):
    _user, workspace, _token = user_a
    mig = import_module("apps.catalog.migrations.0034_backfill_photograde_and_modifiers")
    c1 = CollectionItem.objects.create(
        workspace=workspace,
        title="1921 Morgan Dollar",
        series="Morgan Dollar",
        grade="MS64+ DMPL",
        attributes={"slab_designation": "PCGS OGH CAC Green"},
    )
    c2 = CollectionItem.objects.create(
        workspace=workspace,
        title="1916-D Mercury Dime",
        series="Mercury Dime",
        grade="UNC Details - Cleaned",
    )
    # Reset derived fields to simulate pre-backfill state
    CollectionItem.objects.filter(id__in=[c1.id, c2.id]).update(
        numeric_grade=None,
        strike_designation="NONE",
        is_details_grade=False,
        details_reason="NONE",
        surface_problems=[],
        cac_sticker="NONE",
        slab_generation="",
    )

    mig.backfill_photograde_and_modifiers(django_apps, None)
    c1.refresh_from_db()
    c2.refresh_from_db()

    assert c1.grade == "MS64+ DMPL"
    assert c1.numeric_grade == Decimal("64.0")
    assert c1.strike_designation == "DMPL"
    assert c1.cac_sticker == "GREEN"
    assert c1.slab_generation == "PCGS_OGH"

    assert c2.grade == "UNC Details - Cleaned"
    assert c2.numeric_grade is None
    assert c2.is_details_grade is True
    assert c2.details_reason == "CLEANED"
    assert c2.surface_problems == ["CLEANED"]


@pytest.mark.django_db
def test_numeric_grade_sorting_and_filters_api(client, user_a):
    _user, ws, token = user_a
    hdr = _h(token, ws.id)

    for title, series, grade, strike, color, cac in (
        ("Coin G4", "Morgan Dollar", "G-4", "NONE", "NONE", "NONE"),
        ("Coin VF20", "Morgan Dollar", "VF-20", "NONE", "NONE", "NONE"),
        ("Coin AU58", "Morgan Dollar", "AU-58", "NONE", "NONE", "GREEN"),
        ("Coin MS63", "Franklin Half Dollar", "MS-63", "FBL", "NONE", "NONE"),
        ("Coin MS65", "Lincoln Wheat Cent", "MS-65", "NONE", "RD", "GOLD"),
        ("Coin Ungraded", "Morgan Dollar", "", "NONE", "NONE", "NONE"),
    ):
        resp = client.post(
            "/api/v1/catalog/items",
            data=json.dumps({
                "title": title,
                "series": series,
                "grade": grade,
                "strike_designation": strike,
                "color_designation": color,
                "cac_sticker": cac,
                "auto_appraise": False,
            }),
            content_type="application/json",
            **hdr,
        )
        assert resp.status_code == 201, resp.content

    r_desc = client.get("/api/v1/catalog/items?sort=-numeric_grade", **hdr)
    assert r_desc.status_code == 200
    titles_desc = [row["title"] for row in r_desc.json()]
    assert titles_desc == ["Coin MS65", "Coin MS63", "Coin AU58", "Coin VF20", "Coin G4", "Coin Ungraded"]

    r_fbl = client.get("/api/v1/catalog/items?strike_designation=FBL", **hdr)
    assert [row["title"] for row in r_fbl.json()] == ["Coin MS63"]

    r_cac = client.get("/api/v1/catalog/items?cac_sticker=GREEN", **hdr)
    assert [row["title"] for row in r_cac.json()] == ["Coin AU58"]

    r_rd = client.get("/api/v1/catalog/items?color_designation=RD", **hdr)
    assert [row["title"] for row in r_rd.json()] == ["Coin MS65"]


@pytest.mark.django_db
def test_invalid_designation_http_400_and_multi_problem_details_suppression(client, user_a):
    _user, ws, token = user_a
    hdr = _h(token, ws.id)

    bad = client.post(
        "/api/v1/catalog/items",
        data=json.dumps({
            "title": "1955 Lincoln Wheat Cent",
            "series": "Lincoln Wheat Cent",
            "strike_designation": "FB",
            "auto_appraise": False,
        }),
        content_type="application/json",
        **hdr,
    )
    assert bad.status_code == 400
    assert "Mercury/Roosevelt Dimes" in bad.content.decode()

    ok = client.post(
        "/api/v1/catalog/items",
        data=json.dumps({
            "title": "1881-S Morgan Dollar",
            "series": "Morgan Dollar",
            "year": "1881",
            "mint_mark": "S",
            "category": "SLAB",
            "grading_service": "PCGS",
            "grade": "MS-65",
            "surface_problems": ["CLEANED", "SCRATCHED"],
            "details_reason": "CLEANED",
            "auto_appraise": False,
        }),
        content_type="application/json",
        **hdr,
    )
    assert ok.status_code == 201, ok.content
    data = ok.json()
    assert data["is_details_grade"] is True
    assert data["details_reason"] == "CLEANED"
    assert data["surface_problems"] == ["CLEANED", "SCRATCHED"]

    r_details = client.get("/api/v1/catalog/items?is_details_grade=true", **hdr)
    assert [row["id"] for row in r_details.json()] == [data["id"]]

    # Seed straight-grade MS65_66 guide price vs. ANY baseline; Details must suppress MS65_66
    LocalPriceEntry.objects.create(
        canonical_key="coin:us:morgan_dollar:1881:S",
        asset_class=LocalPriceEntry.AssetClass.COIN,
        grading_tier="TIER_1",
        grade_bucket="MS65_66",
        source_name="TestGuide",
        source_priority=10,
        low_usd=Decimal("200.00"),
        mid_usd=Decimal("240.00"),
        high_usd=Decimal("280.00"),
        as_of_date="2026-12-01",
    )
    LocalPriceEntry.objects.create(
        canonical_key="coin:us:morgan_dollar:1881:S",
        asset_class=LocalPriceEntry.AssetClass.COIN,
        grading_tier="RAW",
        grade_bucket="ANY",
        source_name="TestGuide",
        source_priority=20,
        low_usd=Decimal("35.00"),
        mid_usd=Decimal("42.00"),
        high_usd=Decimal("50.00"),
        as_of_date="2026-12-01",
    )
    item = CollectionItem.objects.get(id=data["id"])
    res = lookup_local_price(item)
    assert res is not None
    assert res["details_suppressed"] is True
    assert res["grade_bucket"] == "ANY"
    assert res["market_value"] == Decimal("42.00")


@pytest.mark.django_db
def test_reference_grading_endpoints(client, user_a):
    _user, ws, token = user_a
    hdr = _h(token, ws.id)

    r_des = client.get("/api/v1/catalog/reference/grading/designations?series=Mercury%20Dime", **hdr)
    assert r_des.status_code == 200
    body = r_des.json()
    assert "FB" in body["eligible_for_item"]["strike_designations"]
    assert "FBL" not in body["eligible_for_item"]["strike_designations"]

    r_pg = client.get("/api/v1/catalog/reference/grading/photograde?series=morgan", **hdr)
    assert r_pg.status_code == 200
    pg = r_pg.json()
    assert len(pg["series"]) == 1
    assert pg["series"][0]["series_id"] == "morgan_dollar"
