"""Tests for complete-static-reference-catalog: packs, coverage, match payloads."""

from __future__ import annotations

import pytest
from django.core.cache import cache
from django.core.management import call_command

from apps.catalog.models import StaticBanknoteSpec, StaticCardSpec, StaticNumismaticSpec
from apps.catalog.reference_catalog import match_static_reference
from apps.catalog.reference_sync import (
    get_reference_coverage_status,
    list_reference_pack_files,
    run_weekly_static_sync,
    seed_static_reference_catalog,
)


@pytest.mark.django_db
def test_list_reference_pack_files_dry_run_lists_packs():
    packs = list_reference_pack_files()
    assert len(packs) >= 19
    assert any(p.get("file", "").endswith("us_morgan_dollars.json") for p in packs)
    dry = seed_static_reference_catalog(dry_run=True)
    assert dry["dry_run"] is True
    assert dry["pack_count"] >= 19


@pytest.mark.django_db
def test_seed_loads_packs_idempotently_and_exceeds_demo_scale():
    counts = seed_static_reference_catalog()
    assert counts["numismatics"] > 100
    assert counts["packs_loaded"] >= 15
    assert StaticNumismaticSpec.objects.count() >= 200
    assert StaticNumismaticSpec.objects.filter(ref_key="us_morgan_1893_s", is_key_date=True).exists()
    assert StaticNumismaticSpec.objects.filter(item_kind="VARIETY").count() >= 10

    again = seed_static_reference_catalog()
    assert again["numismatics"] == counts["numismatics"]
    assert again["banknotes"] == counts["banknotes"]
    assert again["cards"] == counts["cards"]
    assert StaticNumismaticSpec.objects.filter(ref_key="us_morgan_1893_s").count() == 1


@pytest.mark.django_db
def test_coverage_incomplete_before_seed_complete_after():
    # Empty DB (or demo-only) should fail CORE gates
    status_empty = get_reference_coverage_status()
    assert status_empty["domains"]["us_coins"]["complete"] is False

    seed_static_reference_catalog()
    status = get_reference_coverage_status()
    assert status["domains"]["us_coins"]["complete"] is True
    assert status["domains"]["varieties"]["complete"] is True
    assert status["domains"]["banknotes"]["complete"] is True
    assert status["domains"]["bullion"]["complete"] is True
    assert status["domains"]["collection_packs"]["complete"] is True
    assert status["domains"]["cards"]["complete"] is True
    assert status["complete"] is True


@pytest.mark.django_db
def test_match_key_date_mintage_and_specs():
    seed_static_reference_catalog()
    res = match_static_reference("1893-S MORGAN SILVER DOLLAR", {"year": "1893"})
    assert res is not None
    assert res["matched"] is True
    assert res["specs"]["is_key_date"] is True
    assert res["specs"]["mintage"] == 100000
    assert res["specs"]["composition"]
    assert res["specs"]["diameter_mm"]

    vdb = match_static_reference("1909-S VDB LINCOLN CENT", {"year": "1909"})
    assert vdb is not None
    assert vdb["specs"]["is_key_date"] is True
    assert vdb["specs"]["mintage"] == 484000


@pytest.mark.django_db
def test_match_mercury_and_variety_candidates():
    seed_static_reference_catalog()
    mercury = match_static_reference("1916-D MERCURY DIME", {"year": "1916"})
    assert mercury is not None
    assert mercury["specs"]["mintage"] == 264000
    assert mercury["specs"]["diameter_mm"]

    ddo = match_static_reference("1955 DOUBLED DIE OBVERSE LINCOLN CENT", {"year": "1955"})
    assert ddo is not None
    cands = ddo["specs"].get("variety_candidates") or ddo["candidate"].get("variety_candidates") or []
    assert cands or ddo["key"].startswith("us_variety_")


@pytest.mark.django_db
def test_match_bullion_hallmark_friedberg_star_goldback_card_set():
    seed_static_reference_catalog()

    ase = match_static_reference("AMERICAN SILVER EAGLE 1 OZ", {})
    assert ase is not None

    eng = match_static_reference("ENGELHARD 1 OZ SILVER POURED BAR (P-SERIES)", {})
    assert eng is not None

    fr = match_static_reference("FR 1600 SILVER CERTIFICATE", {"catalog_number": "Fr. 1600"})
    assert fr is not None
    assert fr["specs"].get("friedberg_number") or fr["specs"].get("catalog_number")
    assert StaticBanknoteSpec.objects.filter(record_kind="STAR_RUN", is_scarce_run=True).exists()
    assert StaticBanknoteSpec.objects.filter(record_kind="GOLDBACK").count() >= 20

    gb = match_static_reference("UTAH 1 GOLDBACK", {"category": "PAPER"})
    assert gb is not None

    # Card set index offline
    assert StaticCardSpec.objects.filter(card_number="SET_INDEX").exists()
    card = match_static_reference("BASE SET POKEMON", {"set_code": "BS"})
    # set_code may vary; at least iconic seed exists
    assert StaticCardSpec.objects.filter(card_name__icontains="Charizard").exists() or card is not None


@pytest.mark.django_db
def test_weekly_sync_bumps_match_cache_version():
    cache.set("ref:match:version", 5, timeout=None)
    before = cache.get("ref:match:version")
    res = run_weekly_static_sync(offline=True)
    assert res["status"] == "SUCCESS"
    after = cache.get("ref:match:version")
    assert after == before + 1 or after == 2  # incr or first add path


@pytest.mark.django_db
def test_seed_command_dry_run_and_coverage(capsys):
    call_command("seed_static_reference", tier="seed", dry_run=True)
    out = capsys.readouterr().out
    assert "Dry-run" in out or "us_morgan" in out
    call_command("seed_static_reference", coverage=True)
    out2 = capsys.readouterr().out
    assert "Coverage" in out2


@pytest.mark.django_db
def test_reference_coverage_api(api_client, user_a):
    _, _, token_a = user_a
    seed_static_reference_catalog()
    res = api_client.get(
        "/api/v1/catalog/reference/coverage",
        HTTP_AUTHORIZATION=f"Bearer {token_a}",
    )
    assert res.status_code == 200
    body = res.json()
    assert "domains" in body
    assert body["domains"]["us_coins"]["complete"] is True
    assert "min_rows" not in body["domains"]["us_coins"]
    assert body["domains"]["us_coins"]["checklists"]
