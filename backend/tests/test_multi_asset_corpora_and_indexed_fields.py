"""Tests for multi-asset indexed fields, card JSON backfill, Star Note BEP lookup, FRN signatures, Goldback math, LBMA refiners, and TCG packs."""

from __future__ import annotations

import json
from decimal import Decimal
from importlib import import_module
from pathlib import Path

import pytest
from django.apps import apps as django_apps

from apps.catalog.goldback import GOLDBACK_DENOMINATION_WEIGHTS, GOLDBACK_STATES
from apps.catalog.models import CollectionItem
from apps.catalog.reference_data.banknote_guru import (
    GOLDBACK_STATE_MATRIX,
    analyze_us_serial,
    validate_frn_signatures,
)
from apps.catalog.reference_data.refiners import lookup_refiner_stamp
from apps.catalog.reference_models import StaticBanknoteSpec
from apps.grading.banknote import classify_banknote_serial

ROOT = Path(__file__).resolve().parents[2]


def _h(token: str, ws=None) -> dict[str, str]:
    h = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        h["HTTP_X_WORKSPACE_ID"] = str(ws)
    return h


def test_goldback_12_states_unified_and_exact_weights():
    assert len(GOLDBACK_STATES) == 12
    assert set(GOLDBACK_STATE_MATRIX.keys()) == {s.upper() for s in GOLDBACK_STATES}
    assert GOLDBACK_DENOMINATION_WEIGHTS["1/4"] == Decimal("0.000250")
    assert GOLDBACK_DENOMINATION_WEIGHTS["1/2"] == Decimal("0.000500")
    assert GOLDBACK_DENOMINATION_WEIGHTS["1"] == Decimal("0.001000")
    assert GOLDBACK_DENOMINATION_WEIGHTS["100"] == Decimal("0.100000")


def test_frn_signature_matrix_and_refiner_normalization():
    ok = validate_frn_signatures("2017A", "Carranza", "Mnuchin")
    assert ok["valid"] is True and ok["mismatch"] is False

    bad = validate_frn_signatures("2017A", "Rios", "Yellen")
    assert bad["valid"] is False and bad["mismatch"] is True
    assert "2017A" in bad["warning"]

    pamp = lookup_refiner_stamp("PAMP SUISSE 100g 999.9 FINE GOLD")
    assert pamp is not None
    assert pamp["refiner_id"] == "pamp_suisse"
    assert pamp["refiner_accreditation"] == "LBMA_GD"
    assert pamp["standard_purity"] == "0.9999"

    tags = classify_banknote_serial("B00000123*")
    assert "STAR_NOTE" in tags


def test_multi_asset_composite_indexes_present():
    names = {idx.name for idx in CollectionItem._meta.indexes}
    for expected in (
        "cat_item_ws_card_key_idx",
        "cat_item_ws_card_set_idx",
        "cat_item_ws_card_rar_idx",
        "cat_item_ws_friedberg_idx",
        "cat_item_ws_pick_idx",
        "cat_item_ws_frb_dist_idx",
        "cat_item_ws_star_note_idx",
        "cat_item_ws_gb_state_idx",
        "cat_item_ws_paper_qual_idx",
        "cat_item_ws_refiner_id_idx",
        "cat_item_ws_refiner_acc_idx",
        "cat_item_ws_sealed_idx",
    ):
        assert expected in names


@pytest.mark.django_db
def test_star_note_bep_print_run_rarity_lookup():
    StaticBanknoteSpec.objects.create(
        ref_key="STAR-2013-1-B-001",
        record_kind=StaticBanknoteSpec.RecordKind.STAR_RUN,
        title="2013 $1 New York Star Run",
        series="2013",
        denomination="$1",
        frb_district="B2",
        serial_range_start=1,
        serial_range_end=250_000,
        print_run_size=250_000,
        is_scarce_run=True,
    )
    res = analyze_us_serial("B00050123*", series="2013", denomination="$1")
    assert res["is_star_note"] is True
    assert res["star_note_rarity_tier"] == "RARE"
    assert res["print_run_size"] == 250_000


@pytest.mark.django_db
def test_card_json_backfill_and_multi_asset_sql_filters(client, user_a):
    _u, ws, tok = user_a
    hdr = _h(tok, ws.id)

    mig = import_module("apps.catalog.migrations.0038_backfill_multi_asset_card_fields")
    card = CollectionItem.objects.create(
        workspace=ws,
        title="Base Set Charizard",
        category="CARD",
        attributes={
            "card_game": "Pokemon",
            "set_name": "Base Set",
            "set_code": "base1",
            "card_number": "4/102",
            "rarity": "Rare Holo",
            "card_finish": "Holo",
            "card_edition": "Unlimited",
            "language": "English",
            "raw_condition": "NM",
        },
    )
    mig.backfill_multi_asset_card_fields(django_apps, None)
    card.refresh_from_db()
    assert card.card_game == "Pokemon"
    assert card.set_code == "base1"
    assert card.card_number == "4/102"
    assert card.card_rarity == "Rare Holo"
    assert card.card_language == "English"

    note_r = client.post(
        "/api/v1/catalog/items",
        data=json.dumps({
            "title": "2013 $1 Star Note",
            "category": "PAPER",
            "frb_district": "B2",
            "is_star_note": True,
            "star_note_rarity_tier": "RARE",
            "paper_quality_designation": "EPQ",
            "auto_appraise": False,
        }),
        content_type="application/json",
        **hdr,
    )
    assert note_r.status_code == 201, note_r.content

    bar_r = client.post(
        "/api/v1/catalog/items",
        data=json.dumps({
            "title": "PAMP Suisse 100g Gold Bar",
            "category": "BAR",
            "metal_type": "GOLD",
            "refiner_id": "pamp_suisse",
            "refiner_accreditation": "LBMA_GD",
            "is_sealed_assay": True,
            "auto_appraise": False,
        }),
        content_type="application/json",
        **hdr,
    )
    assert bar_r.status_code == 201, bar_r.content

    r_card = client.get("/api/v1/catalog/items?card_game=Pokemon&set_code=base1&card_number=4/102", **hdr)
    assert [row["title"] for row in r_card.json()] == ["Base Set Charizard"]

    r_star = client.get("/api/v1/catalog/items?is_star_note=true&star_note_rarity_tier=RARE", **hdr)
    assert [row["title"] for row in r_star.json()] == ["2013 $1 Star Note"]

    r_bar = client.get("/api/v1/catalog/items?refiner_accreditation=LBMA_GD&is_sealed_assay=true", **hdr)
    assert [row["title"] for row in r_bar.json()] == ["PAMP Suisse 100g Gold Bar"]


@pytest.mark.django_db
def test_tcg_pack_manifest_and_download_api(client, user_a):
    _u, ws, tok = user_a
    hdr = _h(tok, ws.id)

    m = client.get("/api/v1/catalog/reference/tcg-packs/manifest", **hdr)
    assert m.status_code == 200
    packs = m.json()["packs"]
    assert {"pokemon", "mtg", "yugioh"}.issubset(set(packs.keys()))

    p = client.get("/api/v1/catalog/reference/tcg-packs/pokemon", **hdr)
    assert p.status_code == 200
    assert any(t[0] == "base1" and t[1] == "4/102" and t[2] == "Charizard" for t in p.json()["tuples"])
