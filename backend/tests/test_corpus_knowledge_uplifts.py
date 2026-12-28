"""Verification tests for corpus knowledge uplifts #1–#6 (0.20.38)."""

from __future__ import annotations

import json
from io import StringIO
from pathlib import Path

from django.core.management import call_command

from apps.catalog.hydration import enrich_item_from_new_corpus_fields
from apps.catalog.models import CollectionItem
from apps.catalog.reference_data.banknote_guru import lookup_star_note_run
from apps.catalog.reference_data.refiners import load_refiner_rows, lookup_refiner_stamp
from apps.catalog.reference_models import StaticBanknoteSpec, StaticNumismaticSpec
from apps.catalog.reference_sync import seed_static_reference_catalog

ROOT = Path(__file__).resolve().parents[2]
COMPILED_DIR = ROOT / "backend" / "apps" / "catalog" / "fixtures" / "reference" / "compiled"


def test_compiled_corpus_uplift_row_counts_and_no_static_prices():
    manifest = json.loads((COMPILED_DIR / "manifest.json").read_text(encoding="utf-8"))
    chunks = manifest["chunks"]
    assert chunks["coin_master_catalog"]["row_count"] >= 900
    assert chunks["world_ancient"]["row_count"] >= 120
    assert chunks["banknotes"]["row_count"] >= 75
    assert chunks["bullion_refiners"]["row_count"] >= 200
    assert chunks["varieties_and_errors"]["row_count"] >= 400
    assert manifest["total_rows"] >= 2200

    # Ensure zero static USD price columns leaked
    for name, meta in chunks.items():
        rows = json.loads((COMPILED_DIR / meta["file"]).read_text(encoding="utf-8"))
        if rows:
            bad = [k for k in rows[0] if k.endswith("_usd") or "price_guide" in k]
            assert bad == [], f"Forbidden static price columns in {name}: {bad}"

    # Die marker overlays synced across data/, frontend/, mobile/
    ov = json.loads((ROOT / "data" / "corpus" / "die_marker_overlays.json").read_text(encoding="utf-8"))
    assert len(ov["overlays"]) >= 30
    fe_ov = json.loads((ROOT / "frontend" / "src" / "data" / "dieMarkerOverlays.json").read_text(encoding="utf-8"))
    mb_ov = json.loads((ROOT / "mobile" / "src" / "data" / "dieMarkerOverlays.json").read_text(encoding="utf-8"))
    assert len(fe_ov["overlays"]) == len(ov["overlays"]) == len(mb_ov["overlays"])


def test_tcg_and_sports_packs_manifest_and_api(client, user_a):
    _user, ws, token = user_a
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}", "HTTP_X_WORKSPACE_ID": str(ws.id)}
    res = client.get("/api/v1/catalog/reference/tcg-packs/manifest", **headers)
    assert res.status_code == 200
    packs = res.json()["packs"]
    assert set(packs.keys()) == {"pokemon", "mtg", "yugioh", "sports_nfl", "sports_mlb", "sports_nba", "sports_nhl", "sports_soccer"}
    assert packs["pokemon"]["card_count"] >= 200
    assert packs["mtg"]["card_count"] >= 100
    assert packs["yugioh"]["card_count"] >= 75
    assert packs["sports_nfl"]["card_count"] >= 75
    assert packs["sports_mlb"]["card_count"] >= 75
    assert packs["sports_nba"]["card_count"] >= 75

    # Verify flagship sports cards exist offline
    nfl = client.get("/api/v1/catalog/reference/tcg-packs/sports_nfl", **headers)
    assert nfl.status_code == 200
    assert any(t[1] == "167" and "Jalen Hurts" in t[2] for t in nfl.json()["tuples"])

    mlb = client.get("/api/v1/catalog/reference/tcg-packs/sports_mlb", **headers)
    assert mlb.status_code == 200
    assert any(t[1] == "153" and "Shohei Ohtani" in t[2] for t in mlb.json()["tuples"])


def test_dynamic_refiner_lookup_resolves_titanium_geiger_and_everest():
    load_refiner_rows.cache_clear()
    ti = lookup_refiner_stamp("1000g Titanium Bar, Cp Grade 1")
    assert ti is not None
    assert ti["bar_dimensions_mm"] != ""

    gei = lookup_refiner_stamp("Geiger Edelmetalle 50g Silver Bar")
    assert gei is not None
    assert "39.0" in gei["bar_dimensions_mm"]

    mem = lookup_refiner_stamp("1973 Mount Everest Mint First Silver Bar")
    assert mem is not None
    assert mem["bar_dimensions_mm"] != ""


def test_seed_sync_populates_survival_star_runs_and_enrichment(db, user_a):
    _user, ws, _tok = user_a
    seed_static_reference_catalog()
    assert StaticNumismaticSpec.objects.exclude(survival_estimate_total__isnull=True).count() >= 500
    assert StaticBanknoteSpec.objects.filter(record_kind=StaticBanknoteSpec.RecordKind.STAR_RUN).count() >= 250

    # 1957-B Silver Certificate Star Note resolves rarity tier (hyphen normalized)
    star = lookup_star_note_run("1957-B", "$1", "", 1300000)
    assert star is not None
    assert star["star_note_rarity_tier"] in {"RARE", "SCARCE", "SEMI_SCARCE", "COMMON"}

    # Enrichment populates mintage + survival even without static_ref_key
    morgan = CollectionItem.objects.create(
        workspace=ws,
        category="COIN",
        title="1921-D Morgan Dollar",
        series="Morgan Dollar",
        year="1921",
        mint_mark="D",
    )
    enrich_item_from_new_corpus_fields(morgan, save=True)
    morgan.refresh_from_db()
    assert morgan.mintage is not None and morgan.mintage > 0
    assert morgan.survival_estimate_total is not None and morgan.survival_estimate_total > 0


def test_sync_cert_populations_dry_run_and_mocked(db, monkeypatch, user_a):
    _user, ws, _tok = user_a
    CollectionItem.objects.create(
        workspace=ws,
        category="SLAB",
        title="2021 American Silver Eagle",
        grading_service="PCGS",
        cert_number="47336502",
        grade="MS69",
    )
    out = StringIO()
    call_command("sync_cert_populations", "--workspace-id", str(ws.id), "--dry-run", stdout=out)
    assert "Eligible slabs: 1" in out.getvalue()

    def fake_confirm(item, _ws, **kw):
        item.cert_population = 12345
        item.save(update_fields=["cert_population"])
        return {"updated_fields": ["cert_population"]}

    monkeypatch.setattr("apps.catalog.management.commands.sync_cert_populations.confirm_slab_item_certification", fake_confirm)
    out2 = StringIO()
    call_command("sync_cert_populations", "--workspace-id", str(ws.id), "--sleep-ms", "0", stdout=out2)
    assert "updated=1" in out2.getvalue()
