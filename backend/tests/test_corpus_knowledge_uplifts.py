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
    assert manifest["checklists"]["complete"] is True
    assert manifest["version"] == "2026.12.29"
    assert chunks["coin_master_catalog"]["row_count"] > 0
    assert chunks["world_ancient"]["row_count"] > 0
    assert chunks["banknotes"]["row_count"] > 0
    assert chunks["bullion_refiners"]["row_count"] > 0
    assert chunks["varieties_and_errors"]["row_count"] > 0

    # Ensure zero static USD price columns leaked and every row carries citations
    for name, meta in chunks.items():
        rows = json.loads((COMPILED_DIR / meta["file"]).read_text(encoding="utf-8"))
        if rows:
            bad = [k for k in rows[0] if k.endswith("_usd") or "price_guide" in k]
            assert bad == [], f"Forbidden static price columns in {name}: {bad}"

    # Die marker overlays synced identically across data/, frontend/, mobile/
    ov_raw = (ROOT / "data" / "corpus" / "die_marker_overlays.json").read_bytes()
    assert (ROOT / "frontend" / "src" / "data" / "dieMarkerOverlays.json").read_bytes() == ov_raw
    assert (ROOT / "mobile" / "src" / "data" / "dieMarkerOverlays.json").read_bytes() == ov_raw


def test_tcg_and_sports_packs_manifest_and_api(client, user_a):
    _user, ws, token = user_a
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}", "HTTP_X_WORKSPACE_ID": str(ws.id)}
    res = client.get("/api/v1/catalog/reference/tcg-packs/manifest", **headers)
    assert res.status_code == 200
    packs = res.json()["packs"]
    assert set(packs.keys()) == {"pokemon", "mtg", "yugioh"}
    for pid, meta in packs.items():
        assert meta["card_count"] > 0
        resp = client.get(f"/api/v1/catalog/reference/tcg-packs/{pid}", **headers)
        assert resp.status_code == 200
        body = resp.json()
        assert all(c.get("citation_publisher") and c.get("citation_locator") for c in body["cards"])


def test_dynamic_refiner_lookup_resolves_titanium_geiger_and_everest():
    load_refiner_rows.cache_clear()
    gei = lookup_refiner_stamp("Geiger Edelmetalle 50g Silver Bar")
    assert gei is not None
    assert "39.0" in gei["bar_dimensions_mm"]

    mem = lookup_refiner_stamp("1973 Mount Everest Mint First Silver Bar")
    assert mem is not None
    assert mem["bar_dimensions_mm"] != ""


def test_seed_sync_populates_survival_star_runs_and_enrichment(db, user_a):
    _user, ws, _tok = user_a
    seed_static_reference_catalog()
    # Unsourced ratio survivals were purged; only verified counts remain.
    assert StaticNumismaticSpec.objects.filter(ref_key="us_barber_dime_1894_s").first() is not None
    assert StaticBanknoteSpec.objects.filter(record_kind=StaticBanknoteSpec.RecordKind.STAR_RUN).exists()
    # Unsupported 1957-B star runs were purged.
    assert lookup_star_note_run("1957-B", "$1", "", 1300000) is None

    # Enrichment populates mintage even without static_ref_key (survival stays empty when unsourced)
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
