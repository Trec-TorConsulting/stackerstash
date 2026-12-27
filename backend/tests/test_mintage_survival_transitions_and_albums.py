"""Tests for mintage/survival columns, transition-year fixes, Goldback 25 slot, 76-slot Dansco 7070, and uncorrupted collector sets."""

from __future__ import annotations

import json
from importlib import import_module
from pathlib import Path

import pytest
from django.apps import apps as django_apps

from apps.catalog.collection_completeness import seed_core_collection_packs
from apps.catalog.collection_models import CollectionPack
from apps.catalog.models import CollectionItem
from apps.catalog.reference_data.constants import detect_transition_year_metal
from apps.catalog.spot_checks import build_spot_checks
from apps.registry.models import RegistryTemplate
from apps.registry.seeding import seed_registry_templates

ROOT = Path(__file__).resolve().parents[2]


def _h(token: str, ws=None) -> dict[str, str]:
    h = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        h["HTTP_X_WORKSPACE_ID"] = str(ws)
    return h


def test_transition_year_bug_fixes():
    cent_1943 = detect_transition_year_metal("United States", "1 Cent", 1943)
    assert cent_1943 is not None
    assert cent_1943["metal_type"] == "STEEL"
    assert cent_1943["is_precious_metal"] is False
    assert "bronze" in cent_1943["wrong_planchet_alert"].lower()

    nick_1942p = detect_transition_year_metal("United States", "Nickel", 1942, "P")
    assert nick_1942p is not None
    assert nick_1942p["metal_type"] == "DUAL_COMPOSITION"
    assert nick_1942p["requires_visual_check"] is True
    assert "Monticello" in nick_1942p["transition_note"]

    nick_1942s = detect_transition_year_metal("United States", "Nickel", 1942, "S")
    assert nick_1942s is not None
    assert nick_1942s["metal_type"] == "SILVER"

    sba_1979 = detect_transition_year_metal("United States", "Susan B. Anthony Dollar", 1979, "P")
    assert sba_1979 is not None
    assert "WIDE_RIM" in sba_1979["transition_variants"]
    assert "NARROW_RIM" in sba_1979["transition_variants"]

    checks = build_spot_checks({
        "title": "1979-P Susan B. Anthony Dollar",
        "year": "1979",
        "denomination": "Dollar",
        "country": "United States",
    })
    assert any("Wide Rim" in c["title"] for c in checks)


def test_collector_sets_json_all_44_rows_uncorrupted():
    path = ROOT / "backend/apps/catalog/fixtures/reference/compiled/chunks/collector_sets.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    assert len(rows) == 44
    by_id = {r["set_id"]: r for r in rows}
    for set_id in (
        "SET-BUL-LUNAR",
        "SET-BUL-GEIGER-SQ",
        "SET-BUL-VALCAMBI",
        "SET-CUR-SIL-CERT",
        "SET-CUR-USN-RED",
        "SET-CUR-GB-STATE",
        "SET-WLD-CAN-1967",
        "SET-TCG-PKM-BASE",
    ):
        row = by_id[set_id]
        assert str(row["total_slots"]).isdigit() and int(row["total_slots"]) > 0
        assert row["years_covered"]
    sba_sac = by_id["SET-US-1D-SBA-SAC"]
    assert "2000-P Cheerios" in sba_sac["key_slots"]
    assert "2000-W Cheerios" not in sba_sac["key_slots"]


def test_mintage_survival_composite_indexes_present():
    names = {idx.name for idx in CollectionItem._meta.indexes}
    for expected in (
        "cat_item_ws_mintage_idx",
        "cat_item_ws_key_date_idx",
        "cat_item_ws_key_tier_idx",
        "cat_item_ws_surv_ms65_idx",
        "cat_item_ws_yr_mm_idx",
        "cat_item_ws_series_idx",
    ):
        assert expected in names


@pytest.mark.django_db
def test_goldback_25_and_unified_76_slot_dansco_and_whitman():
    seed_core_collection_packs()
    gb = CollectionPack.objects.get(set_key="goldbacks")
    denoms = [s.label for s in gb.slots.all()]
    assert "25 Goldback" in denoms
    assert "20 Goldback" not in denoms
    assert set(s.slot_tier for s in gb.slots.all()).issubset({"KEY_DATE", "SEMI_KEY", "COMMON", "VARIETY"})

    seed_registry_templates()
    dansco = RegistryTemplate.objects.get(slug="dansco-7070-us-type-set")
    assert dansco.slots.count() == 76
    assert dansco.slots.filter(slot_tier="KEY_DATE").exists()

    # Mirrored into CollectionPack from same canonical source
    dansco_pack = CollectionPack.objects.get(set_key="dansco-7070-us-type-set")
    assert dansco_pack.slots.count() == 76

    w1 = RegistryTemplate.objects.get(slug="lincoln-cents-whitman-1")
    w2 = RegistryTemplate.objects.get(slug="lincoln-cents-whitman-2")
    assert w1.slots.count() > 50
    assert w2.slots.count() > 50


@pytest.mark.django_db
def test_backfill_cert_pop_and_key_date_tier(user_a):
    _u, ws, _tok = user_a
    mig = import_module("apps.catalog.migrations.0036_backfill_cert_population_and_key_tier")
    item = CollectionItem.objects.create(
        workspace=ws,
        title="1909-S VDB Lincoln Cent",
        is_key_date=True,
        attributes={"cert_population": "240", "cert_population_higher": "18"},
    )
    bad = CollectionItem.objects.create(
        workspace=ws,
        title="Malformed pop item",
        attributes={"cert_population": "N/A", "cert_population_higher": "bad"},
    )
    CollectionItem.objects.filter(id__in=[item.id, bad.id]).update(
        cert_population=None,
        cert_population_higher=None,
        key_date_tier="COMMON",
    )
    mig.backfill_cert_pop_and_key_tier(django_apps, None)
    item.refresh_from_db()
    bad.refresh_from_db()

    assert item.cert_population == 240
    assert item.cert_population_higher == 18
    assert item.key_date_tier == "KEY_DATE"
    assert bad.cert_population is None
    assert bad.cert_population_higher is None


@pytest.mark.django_db
def test_api_filters_and_sorts_by_conditional_rarity_and_survival(client, user_a):
    _u, ws, tok = user_a
    hdr = _h(tok, ws.id)

    for title, mintage, tier, surv_total, surv_ms65, variant in (
        ("Common Morgan", 20000000, "COMMON", 500000, 15000, ""),
        ("Conditional Morgan A", 12000000, "CONDITIONAL_RARITY", 12000, 250, ""),
        ("Conditional Morgan B", 14000000, "CONDITIONAL_RARITY", 8000, 90, ""),
        ("1982 Small Date Copper", 1000000, "KEY_DATE", 5000, 50, "COPPER_SMALL_DATE"),
    ):
        r = client.post(
            "/api/v1/catalog/items",
            data=json.dumps({
                "title": title,
                "mintage": mintage,
                "key_date_tier": tier,
                "survival_estimate_total": surv_total,
                "survival_estimate_ms65": surv_ms65,
                "transition_variant": variant,
                "auto_appraise": False,
            }),
            content_type="application/json",
            **hdr,
        )
        assert r.status_code == 201, r.content

    res = client.get(
        "/api/v1/catalog/items?key_date_tier=CONDITIONAL_RARITY&sort=survival_estimate_ms65",
        **hdr,
    )
    assert res.status_code == 200
    assert [row["title"] for row in res.json()] == ["Conditional Morgan B", "Conditional Morgan A"]

    res_var = client.get("/api/v1/catalog/items?transition_variant=COPPER_SMALL_DATE", **hdr)
    assert [row["title"] for row in res_var.json()] == ["1982 Small Date Copper"]
