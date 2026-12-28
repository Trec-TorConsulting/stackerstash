"""Tests for Phase 0 (full wiring, snapshot speedup, RAG grounding, scheduled pop sync) and Domain 10 expansions."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import pytest
from django.conf import settings
from django.core.cache import cache

from apps.catalog.management.commands.sync_cert_populations import (
    SUPPORTED_POP_SERVICES,
    sync_slab_cert_populations,
)
from apps.catalog.models import StaticBanknoteSpec, StaticCardSpec, StaticNumismaticSpec
from apps.catalog.reference_catalog import (
    clear_static_reference_snapshot_cache,
    match_static_reference,
)
from apps.catalog.reference_data.authentication import get_physical_profile_for_item
from apps.catalog.reference_data.refiners import lookup_refiner_stamp
from apps.catalog.reference_sync import seed_static_reference_catalog
from apps.vision.prompt_prefix import split_instruction_prefix
from apps.vision.services import IDENTIFICATION_PROMPT, _build_corpus_rag_context, _enrich_preview_from_corpus

ROOT = Path(__file__).resolve().parents[2]
CORPUS_DIR = ROOT / "data" / "corpus"
TCG_DIR = ROOT / "backend" / "apps" / "catalog" / "fixtures" / "reference" / "compiled" / "tcg_packs"
FORBIDDEN_PRICE_RE = re.compile(r"(price|usd|value_usd|market_value)", re.I)


def _csv_rows(name: str) -> tuple[list[str], list[dict[str, str]]]:
    with (CORPUS_DIR / name).open(encoding="utf-8", newline="") as fh:
        r = csv.DictReader(fh)
        return list(r.fieldnames or []), list(r)


def test_domain10_csv_row_floors_and_no_usd_prices() -> None:
    expected_floors = {
        "coin_master_catalog.csv": 2600,
        "varieties_and_errors.csv": 750,
        "banknote_rules.csv": 220,
        "bullion_refiners.csv": 450,
        "world_ancient_taxonomy.csv": 400,
        "cards_ocr.csv": 120,
    }
    for fname, floor in expected_floors.items():
        fields, rows = _csv_rows(fname)
        assert len(rows) >= floor, f"{fname}: expected >= {floor}, got {len(rows)}"
        assert not [f for f in fields if FORBIDDEN_PRICE_RE.search(f)], f"Forbidden price col in {fname}: {fields}"

    # Generic ERR-* rows must keep year="" for regex hygiene
    _, vrows = _csv_rows("varieties_and_errors.csv")
    bad_err_years = [r["variety_id"] for r in vrows if r["variety_id"].startswith("ERR") and r.get("year") == "0"]
    assert not bad_err_years, f"Generic error rows with year=0: {bad_err_years[:5]}"

    # Slab rules cover PSA, BGS, SGC, CGC, TAG
    _, srows = _csv_rows("slab_and_barcode_rules.csv")
    svcs = {r["service_code"].upper() for r in srows}
    for needed in ("PCGS", "NGC", "CACG", "ANACS", "ICG", "PSA", "BGS", "SGC", "CGC", "TAG"):
        assert needed in svcs


def test_domain10_overlays_mirrored_and_150_plus() -> None:
    canon = (CORPUS_DIR / "die_marker_overlays.json").read_text(encoding="utf-8")
    web = (ROOT / "frontend" / "src" / "data" / "dieMarkerOverlays.json").read_text(encoding="utf-8")
    mob = (ROOT / "mobile" / "src" / "data" / "dieMarkerOverlays.json").read_text(encoding="utf-8")
    assert canon == web == mob
    doc = json.loads(canon)
    assert len(doc["overlays"]) >= 150


def test_domain10_eight_tcg_and_sports_packs() -> None:
    manifest = json.loads((TCG_DIR / "manifest.json").read_text(encoding="utf-8"))
    packs = manifest["packs"]
    expected = {"pokemon", "mtg", "yugioh", "sports_nfl", "sports_mlb", "sports_nba", "sports_nhl", "sports_soccer"}
    assert expected.issubset(set(packs.keys()))
    total_cards = sum(int(p["card_count"]) for p in packs.values())
    assert total_cards >= 2500
    assert packs["pokemon"]["card_count"] >= 600
    assert packs["mtg"]["card_count"] >= 450
    assert packs["yugioh"]["card_count"] >= 300


def test_domain10_star_runs_and_refiner_acoustics() -> None:
    stars_path = ROOT / "backend" / "apps" / "catalog" / "fixtures" / "reference" / "packs" / "banknotes" / "us_star_runs.json"
    stars = json.loads(stars_path.read_text(encoding="utf-8"))
    assert len(stars) >= 1400

    ref = lookup_refiner_stamp("PAMP Suisse 10 oz Silver Bar")
    assert ref is not None
    assert ref["refiner_id"] == "pamp_suisse"

    ping = get_physical_profile_for_item(title="Australian Silver Kangaroo 1 oz")
    assert ping is not None
    assert ping.get("f1_hz")


def test_phase0_celery_beat_and_rag_prompt_cache_safety() -> None:
    assert "sync-cert-populations-daily" in settings.CELERY_BEAT_SCHEDULE
    assert set(SUPPORTED_POP_SERVICES) == {"PCGS", "NGC", "CACG", "ANACS"}

    rag = _build_corpus_rag_context(
        "PAMP SUISSE 10 OZ SILVER BAR",
        {"serial_number": "B12345678*"},
        {
            "candidate": {"title": "1955 Lincoln Cent"},
            "specs": {"mintage": 249820000, "survival_estimate_total": 1800000},
        },
    )
    assert 1 <= len(rag) <= 3
    prompt = IDENTIFICATION_PROMPT + "\nLocal reference hints:\n- " + "\n- ".join(rag)
    sys_text, user_text = split_instruction_prefix(prompt, IDENTIFICATION_PROMPT)
    assert sys_text.strip() == IDENTIFICATION_PROMPT.strip()
    assert "Local reference hints:" in user_text


@pytest.mark.django_db
def test_phase0_full_seed_and_snapshot_cache_and_preview_enrichment() -> None:
    res = seed_static_reference_catalog()
    expanded = res.get("expanded_corpus_synced") or {}
    assert expanded.get("world_ancient", 0) >= 400
    assert expanded.get("banknotes", 0) >= 220
    assert expanded.get("bullion_refiners", 0) >= 450
    assert expanded.get("varieties_errors", 0) >= 750
    assert expanded.get("coin_master_catalog", 0) >= 2600
    assert expanded.get("tcg_packs", 0) >= 2500

    assert StaticBanknoteSpec.objects.filter(record_kind="STAR_RUN").count() >= 1400
    assert StaticCardSpec.objects.count() >= 2500
    assert StaticNumismaticSpec.objects.count() >= 5000

    clear_static_reference_snapshot_cache()
    cache.delete("ref:match:version")
    match_static_reference("1921 MORGAN DOLLAR", {"year": "1921"})
    # Second call should use warm in-memory snapshot cleanly
    hit2 = match_static_reference("1893-S MORGAN SILVER DOLLAR", {"year": "1893", "mint_mark": "S"})
    assert hit2 is not None and hit2.get("matched") is True

    # Preview enrichment populates survival/refiner fields
    preview = {"category": "BAR", "title": "Geiger Edelmetalle 100g Silver Bar"}
    _enrich_preview_from_corpus(preview, "GEIGER 100G", {}, {})
    assert preview.get("refiner_id")

    # Dry-run multi-service pop sync succeeds cleanly
    sync_res = sync_slab_cert_populations(limit=5, dry_run=True)
    assert sync_res["dry_run"] is True
    assert set(sync_res["services"]) == {"PCGS", "NGC", "CACG", "ANACS"}


@pytest.mark.django_db
def test_inverted_token_index_speed_and_parity() -> None:
    import time

    seed_static_reference_catalog()
    clear_static_reference_snapshot_cache()
    # Warm snapshot once
    warm = match_static_reference("1921 MORGAN DOLLAR", {"year": "1921"})
    assert warm is not None and warm["matched"] is True

    # Verify exact parity on canonical precision items
    expected = [
        ("1916-D MERCURY DIME", {"year": "1916", "mint_mark": "D"}, "us_mercury_1916_d"),
        ("1960-D LINCOLN MEMORIAL CENT", {"year": "1960", "mint_mark": "D"}, "us_lincoln_mem_1960_d"),
        ("2026-D JEFFERSON NICKEL", {"year": "2026", "mint_mark": "D"}, "us_jefferson_2026_d"),
    ]
    for q, h, want in expected:
        res = match_static_reference(q, h)
        assert res is not None and res["key"] == want, f"{q}: expected {want}, got {res and res.get('key')}"

    # Benchmark 300 distinct queries bypassing Redis cache via unique trailing tokens
    base_queries = [
        ("1893-S MORGAN SILVER DOLLAR", {"year": "1893", "mint_mark": "S"}),
        ("1955 LINCOLN CENT DOUBLED DIE", {"year": "1955"}),
        ("1937-D BUFFALO NICKEL", {"year": "1937", "mint_mark": "D"}),
        ("2024 AMERICAN SILVER EAGLE", {"year": "2024"}),
        ("PAMP SUISSE 10 OZ SILVER BAR", {}),
        ("GEIGER EDELMETALLE 100G SILVER BAR", {}),
        ("CANADIAN SILVER MAPLE LEAF 1 OZ", {}),
        ("SOUTH AFRICAN KRUGERRAND 1 OZ", {}),
        ("AUSTRALIAN SILVER KANGAROO 1 OZ", {}),
        ("1921 PEACE DOLLAR", {"year": "1921"}),
    ]
    t0 = time.monotonic()
    for i in range(300):
        q, h = base_queries[i % len(base_queries)]
        match_static_reference(f"{q} QIDX{i}", h)
    elapsed = time.monotonic() - t0
    assert elapsed < 2.0, f"Inverted index took too long for 300 cold-cache queries: {elapsed:.2f}s"


@pytest.mark.django_db
def test_recalibrate_hydration_runs_corpus_enrichment(user_a) -> None:
    from apps.catalog.models import CollectionItem
    from apps.valuation.management.commands.recalibrate_vault_valuations import _apply_hydration

    _user, ws, _tok = user_a
    seed_static_reference_catalog()
    bar = CollectionItem.objects.create(
        workspace=ws,
        category="BAR",
        title="Geiger Edelmetalle 50g Silver Bar",
    )
    _apply_hydration(bar, pcgs_token="", numista_key="")
    assert bar.refiner_id
    assert bar.bar_dimensions_mm

    coin = CollectionItem.objects.create(
        workspace=ws,
        category="COIN",
        title="1921-D Morgan Dollar",
        series="Morgan Dollar",
        year="1921",
        mint_mark="D",
    )
    _apply_hydration(coin, pcgs_token="", numista_key="")
    assert coin.survival_estimate_total is not None and coin.survival_estimate_total > 0
