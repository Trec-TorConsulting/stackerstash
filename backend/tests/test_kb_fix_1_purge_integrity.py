"""Integrity tests for kb-fix-1-purge-synthetic-corpus."""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import shutil
from decimal import Decimal
from io import StringIO
from pathlib import Path

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.catalog.collection_completeness import seed_core_collection_packs
from apps.catalog.collection_models import CollectionPack
from apps.catalog.models import CollectionItem
from apps.catalog.reference_data.constants import detect_transition_year_metal
from apps.catalog.reference_models import (
    CorpusRepairEntry,
    CorpusRepairRun,
    ReferenceSyncLog,
    StaticBanknoteSpec,
    StaticCardSpec,
    StaticNumismaticSpec,
)
from apps.catalog.reference_sync import seed_static_reference_catalog
from apps.valuation.appraisal_cache import canonical_cache_key
from apps.vision.cache import lookup_image_cache, store_image_cache
from apps.vision.models import ImageIdentificationCache

ROOT = Path(__file__).resolve().parents[2]
CORPUS_DIR = ROOT / "data" / "corpus"
RETR_DIR = CORPUS_DIR / "retractions"
COMPILED_DIR = ROOT / "backend" / "apps" / "catalog" / "fixtures" / "reference" / "compiled"
PACKS_DIR = ROOT / "backend" / "apps" / "catalog" / "fixtures" / "reference" / "packs"
COMPILER_SCRIPT = ROOT / "scripts" / "compile_static_corpus.py"
TCG_COMPILER_SCRIPT = ROOT / "scripts" / "compile_tcg_packs.py"


def _load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _load_ledger(name: str) -> list[dict]:
    p = RETR_DIR / f"{name}.jsonl"
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_retraction_ledger_counts_match_summary_and_keys_absent():
    summary = json.loads((RETR_DIR / "summary.json").read_text(encoding="utf-8"))
    for ds, meta in summary["datasets"].items():
        rows = _load_ledger(ds)
        assert len(rows) == meta["retracted"], f"{ds}: ledger mismatch"

    csv_checks = [
        ("coin_master_catalog", CORPUS_DIR / "coin_master_catalog.csv", "ref_key"),
        ("varieties_and_errors", CORPUS_DIR / "varieties_and_errors.csv", "variety_id"),
        ("world_ancient", CORPUS_DIR / "world_ancient_taxonomy.csv", "corpus_id"),
        ("bullion_refiners", CORPUS_DIR / "bullion_refiners.csv", "refiner_id"),
        ("bullion_refiners", ROOT / "backend" / "apps" / "catalog" / "reference_data" / "bullion_refiners.csv", "refiner_id"),
        ("banknotes", CORPUS_DIR / "banknote_rules.csv", "record_id"),
        ("cards_ocr", CORPUS_DIR / "cards_ocr.csv", "record_id"),
    ]
    for ds, path, pk in csv_checks:
        bad = {r["key"] for r in _load_ledger(ds)}
        with path.open(encoding="utf-8", newline="") as f:
            present = {r[pk] for r in csv.DictReader(f)}
        assert bad.isdisjoint(present), f"{ds} leaked retracted keys into {path}: {bad & present}"

    bad_stars = {r["key"] for r in _load_ledger("us_star_runs")}
    stars = json.loads((PACKS_DIR / "banknotes" / "us_star_runs.json").read_text(encoding="utf-8"))
    assert bad_stars.isdisjoint({r["ref_key"] for r in stars})

    # Overlays byte-identical and free of retracted keys
    bad_ov = {r["key"] for r in _load_ledger("die_marker_overlays")}
    ov_bytes = (CORPUS_DIR / "die_marker_overlays.json").read_bytes()
    assert (ROOT / "frontend" / "src" / "data" / "dieMarkerOverlays.json").read_bytes() == ov_bytes
    assert (ROOT / "mobile" / "src" / "data" / "dieMarkerOverlays.json").read_bytes() == ov_bytes
    ov_doc = json.loads(ov_bytes.decode("utf-8"))
    assert bad_ov.isdisjoint({o.get("id") for o in ov_doc["overlays"]})

    # Refiners CSV mirrored identically
    assert (CORPUS_DIR / "bullion_refiners.csv").read_bytes() == (
        ROOT / "backend" / "apps" / "catalog" / "reference_data" / "bullion_refiners.csv"
    ).read_bytes()


def test_tcg_packs_no_placeholders_valid_sha_and_empty_omitted(tmp_path: Path):
    tcg_dir = COMPILED_DIR / "tcg_packs"
    manifest = json.loads((tcg_dir / "manifest.json").read_text(encoding="utf-8"))
    for pid, meta in manifest["packs"].items():
        data = (tcg_dir / meta["file"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == meta["sha256"]
        payload = json.loads(data.decode("utf-8"))
        for card in payload["cards"]:
            nm = card["card_name"]
            assert "Card #" not in nm and "Staple #" not in nm and "D001" not in card["card_number"], f"{pid}: {card}"
            assert card["citation_publisher"] and card["citation_locator"]

    # Empty pack is omitted from manifest
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()
    (in_dir / "empty_pack.json").write_text(json.dumps({"franchise": "empty", "name": "Empty", "cards": []}))
    mod = _load_mod("compile_tcg_packs_test", TCG_COMPILER_SCRIPT)
    out = mod.compile_tcg_packs(input_dir=in_dir, out_dir=out_dir)
    assert "empty_pack" not in out
    assert not (out_dir / "empty_pack.json").exists()


def test_ratio_survival_cleared_curated_key_dates_preserved_and_known_errors_blocked(tmp_path: Path):
    with (CORPUS_DIR / "coin_master_catalog.csv").open(encoding="utf-8", newline="") as f:
        rows = {r["ref_key"]: r for r in csv.DictReader(f)}
    assert rows["kd_morgan_dollar_1893_s"]["key_date_tier"] == "KEY_DATE"
    assert rows["us_lincoln_mem_1995"]["key_date_tier"] == ""
    assert rows["kd_roosevelt_dime_1949_s"]["original_mintage"] == "13510000"
    assert rows["kd_morgan_dollar_1893_s"]["survival_estimate_total"] == ""
    assert rows["us_barber_dime_1894_s"]["survival_estimate_total"] == "9"

    # Compiler rejects reintroduced wrong value from known_errors.csv
    bad_corpus = tmp_path / "corpus"
    shutil.copytree(CORPUS_DIR, bad_corpus)
    cmc_p = bad_corpus / "coin_master_catalog.csv"
    with cmc_p.open(encoding="utf-8", newline="") as f:
        rd = csv.DictReader(f)
        h = list(rd.fieldnames or [])
        crows = list(rd)
    for r in crows:
        if r["ref_key"] == "kd_roosevelt_dime_1949_s":
            r["original_mintage"] = "1351"
    with cmc_p.open("w", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=h, lineterminator="\n")
        wr.writeheader()
        wr.writerows(crows)
    mod = _load_mod("compile_static_corpus_test", COMPILER_SCRIPT)
    with pytest.raises(ValueError, match="kd_roosevelt_dime_1949_s"):
        mod.compile_corpus(
            corpus_dir=bad_corpus,
            build_dir=tmp_path / "b",
            compiled_dir=tmp_path / "c",
            packs_dir=PACKS_DIR,
            skip_packs=True,
        )


def test_canadian_dime_uk_shilling_and_transition_rule_regressions():
    wcm = json.loads((PACKS_DIR / "numismatics" / "world_circulating_majors.json").read_text(encoding="utf-8"))
    dime = next(r for r in wcm if r["ref_key"] == "ca_dime80_type")
    shil = next(r for r in wcm if r["ref_key"] == "uk_shilling_925_type")
    assert Decimal(dime["gross_weight_grams"]) == Decimal("2.33")
    assert Decimal(dime["diameter_mm"]) == Decimal("18.03")
    assert Decimal(shil["gross_weight_grams"]) == Decimal("5.66")

    # Exercise Canadian pre-1920 (.925) and 1968 dollar (pure nickel) rules
    sterling = detect_transition_year_metal("Canada", "10 Cents", 1918)
    assert sterling is not None and sterling["purity"] == Decimal("0.925000")
    dol68 = detect_transition_year_metal("Canada", "Dollar", 1968)
    assert dol68 is not None and dol68["metal_type"] == "NONE" and dol68["is_precious_metal"] is False
    dime68 = detect_transition_year_metal("Canada", "Dime", 1968)
    assert dime68 is not None and dime68["purity"] == Decimal("0.500000")


@pytest.mark.django_db
def test_prune_recomputes_and_preserves_live_feed_rows():
    seed_static_reference_catalog()
    # Retracted corpus-owned rows should be deleted
    StaticNumismaticSpec.objects.create(
        ref_key="retracted_fake_coin",
        title="Retracted Fake",
        source_name="US_MINT_PD_DOMAIN10",
    )
    StaticBanknoteSpec.objects.create(
        ref_key="retracted_fake_star",
        record_kind="STAR_RUN",
        title="Retracted Star",
        source_name="BEP_PD",
    )
    # Live-feed row must survive pruning
    StaticCardSpec.objects.create(
        ref_key="live_scryfall_keep",
        card_game="MTG",
        set_name="Test",
        card_number="1",
        card_name="Live Card",
        source_name="SCRYFALL_PUBLIC",
    )
    # Poison copied mintage/survival on a valid pack row
    spec = StaticNumismaticSpec.objects.get(ref_key="us_morgan_1893_s")
    spec.survival_estimate_total = 999999
    spec.save(update_fields=["survival_estimate_total"])

    res = seed_static_reference_catalog()
    assert res["pruned"]["numismatics"] >= 1
    assert res["pruned"]["banknotes"] >= 1
    assert not StaticNumismaticSpec.objects.filter(ref_key="retracted_fake_coin").exists()
    assert not StaticBanknoteSpec.objects.filter(ref_key="retracted_fake_star").exists()
    assert StaticCardSpec.objects.filter(ref_key="live_scryfall_keep").exists()

    spec.refresh_from_db()
    assert spec.survival_estimate_total is None

    log = ReferenceSyncLog.objects.order_by("-started_at").first()
    assert log is not None and "pruned" in json.loads(log.error_message)


@pytest.mark.django_db
def test_bundle_version_invalidates_identification_and_appraisal_caches(monkeypatch, user_a):
    _user, ws, _tok = user_a
    # Seed image cache under current bundle version
    img = (b"\x89PNG\r\n\x1a\n" + b"0" * 64, "image/png")
    store_image_cache(ws, [img], "TEST", {"category": "COIN", "title": "1921 Morgan"})
    assert lookup_image_cache(ws, [img]) is not None

    item = CollectionItem.objects.create(workspace=ws, category="COIN", title="1921 Morgan")
    key_v1 = canonical_cache_key(item)

    # Simulate bundle version bump
    monkeypatch.setattr("apps.catalog.corpus_views.get_current_corpus_bundle_version", lambda: "9999.99.99")
    cache.clear()
    assert lookup_image_cache(ws, [img]) is None
    assert canonical_cache_key(item) != key_v1

    # dHash path ignores stale bundle version too
    entry = ImageIdentificationCache.objects.filter(workspace=ws).first()
    assert entry is not None
    entry.dhash = "0000000000000000"
    entry.dhashes = ["0000000000000000"]
    entry.save(update_fields=["dhash", "dhashes"])
    assert lookup_image_cache(ws, [img]) is None


@pytest.mark.django_db
def test_seed_core_collection_packs_prunes_stale_seeded_pack():
    CollectionPack.objects.create(
        set_key="stale-retracted-card-pack",
        name="Stale Pack",
        category=CollectionPack.Category.CARD,
        provenance=CollectionPack.Provenance.SEEDED,
    )
    CollectionPack.objects.create(
        set_key="learned-keep-pack",
        name="Learned Pack",
        category=CollectionPack.Category.CARD,
        provenance=CollectionPack.Provenance.PROMOTED,
    )
    seed_core_collection_packs()
    assert not CollectionPack.objects.filter(set_key="stale-retracted-card-pack").exists()
    assert CollectionPack.objects.filter(set_key="learned-keep-pack").exists()


@pytest.mark.django_db
def test_repair_retracted_corpus_fields_full_lifecycle(user_a, tmp_path: Path):
    _user, ws, _tok = user_a
    # Item 1: corpus-provenanced value WITH verified replacement in known_errors.csv
    item_replace = CollectionItem.objects.create(
        workspace=ws,
        category="COIN",
        title="1949-S Roosevelt Dime",
        series="Roosevelt Dime",
        year="1949",
        mint_mark="S",
        static_ref_key="kd_roosevelt_dime_1949_s",
        mintage=1351,
        specs_provenance={"mintage": "CORPUS"},
    )
    # Item 2: corpus-provenanced retracted value WITH NO replacement (cleared)
    ledger_dir = tmp_path / "retractions"
    ledger_dir.mkdir()
    (ledger_dir / "coin_master_catalog.jsonl").write_text(
        json.dumps({
            "key": "fake_1999",
            "natural_key": {"series_name": "Morgan Dollar", "year": "1999", "mint_mark": ""},
            "values": {"original_mintage": "55555"},
        }) + "\n",
        encoding="utf-8",
    )
    item_clear = CollectionItem.objects.create(
        workspace=ws,
        category="COIN",
        title="1999 Morgan Dollar",
        series="Morgan Dollar",
        year="1999",
        mintage=55555,
        specs_provenance={"mintage": "CORPUS"},
    )
    # Item 3: USER provenance preserved
    item_user = CollectionItem.objects.create(
        workspace=ws,
        category="COIN",
        title="1949-S Roosevelt Dime User",
        series="Roosevelt Dime",
        year="1949",
        mint_mark="S",
        static_ref_key="kd_roosevelt_dime_1949_s",
        mintage=1351,
        specs_provenance={"mintage": "USER"},
    )
    # Item 4: locked item preserved
    CollectionItem.objects.create(
        workspace=ws,
        category="COIN",
        title="1949-S Roosevelt Dime Locked",
        series="Roosevelt Dime",
        year="1949",
        mint_mark="S",
        static_ref_key="kd_roosevelt_dime_1949_s",
        mintage=1351,
        is_locked=True,
        specs_provenance={"mintage": "CORPUS"},
    )
    item_locked = CollectionItem.objects.get(workspace=ws, title="1949-S Roosevelt Dime Locked")
    # Item 5: unprovenanced match reported only
    item_unprov = CollectionItem.objects.create(
        workspace=ws,
        category="COIN",
        title="1949-S Roosevelt Dime Unprov",
        series="Roosevelt Dime",
        year="1949",
        mint_mark="S",
        static_ref_key="kd_roosevelt_dime_1949_s",
        mintage=1351,
        specs_provenance={},
    )

    # Dry run writes nothing
    out_dry = StringIO()
    call_command("repair_retracted_corpus_fields", "--dry-run", "--workspace", str(ws.id), stdout=out_dry)
    dry = json.loads(out_dry.getvalue())
    assert dry["dry_run"] is True and dry["replaced"] == 1 and dry["user_preserved"] == 1
    assert dry["locked_items"] == 1 and dry["unprovenanced_manual_review"] == 1
    assert CorpusRepairRun.objects.count() == 0

    # Real run replaces item_replace
    out_run = StringIO()
    call_command("repair_retracted_corpus_fields", "--workspace", str(ws.id), stdout=out_run)
    summary = json.loads(out_run.getvalue())
    run_id = summary["run_id"]
    item_replace.refresh_from_db()
    item_user.refresh_from_db()
    item_locked.refresh_from_db()
    item_unprov.refresh_from_db()
    assert item_replace.mintage == 13510000
    assert item_user.mintage == 1351
    assert item_locked.mintage == 1351
    assert item_unprov.mintage == 1351

    # Idempotent second run changes nothing
    out_idem = StringIO()
    call_command("repair_retracted_corpus_fields", "--workspace", str(ws.id), stdout=out_idem)
    assert json.loads(out_idem.getvalue())["replaced"] == 0

    # Rollback restores item_replace
    out_rb = StringIO()
    call_command("repair_retracted_corpus_fields", "--rollback", run_id, stdout=out_rb)
    assert json.loads(out_rb.getvalue())["restored"] == 1
    item_replace.refresh_from_db()
    assert item_replace.mintage == 1351

    # Clear path using custom ledger_dir
    out_clr = StringIO()
    call_command("repair_retracted_corpus_fields", "--ledger-dir", str(ledger_dir), "--workspace", str(ws.id), stdout=out_clr)
    clr = json.loads(out_clr.getvalue())
    assert clr["cleared"] == 1
    item_clear.refresh_from_db()
    assert item_clear.mintage is None
    assert "mintage" not in (item_clear.specs_provenance or {})

    # Rollback skips user-edited field
    item_clear.mintage = 777
    item_clear.save(update_fields=["mintage"])
    out_rb2 = StringIO()
    call_command("repair_retracted_corpus_fields", "--rollback", clr["run_id"], stdout=out_rb2)
    assert json.loads(out_rb2.getvalue())["skipped"] == 1

    # __str__ coverage & error paths
    run = CorpusRepairRun.objects.get(id=run_id)
    entry = CorpusRepairEntry.objects.filter(run=run).first()
    assert str(run) and str(entry)
    with pytest.raises(CommandError):
        call_command("repair_retracted_corpus_fields", "--rollback", run_id)
    with pytest.raises(CommandError):
        call_command("repair_retracted_corpus_fields", "--rollback", "00000000-0000-0000-0000-000000000000")
    with pytest.raises(CommandError):
        call_command("repair_retracted_corpus_fields", "--ledger-dir", str(tmp_path / "missing"))

    # Cover Decimal/None/card-key/fallback branches in repair helper and corpus bundle version
    from apps.catalog.corpus_views import get_current_corpus_bundle_version
    from apps.catalog.management.commands.repair_retracted_corpus_fields import (
        _deserialize_val,
        _item_natural_keys,
        _load_retracted_index,
        _serialize_val,
    )

    assert _serialize_val(Decimal("3.11")) == "3.11"
    assert _deserialize_val("diameter_mm", None) is None
    assert _deserialize_val("diameter_mm", "19.05") == Decimal("19.05")
    assert _deserialize_val("variety", "FS-101") == "FS-101"
    card_item = CollectionItem(workspace=ws, category="CARD", title="Charizard", set_name="base1", card_number="4/102")
    assert "card:base1:4102" in _item_natural_keys(card_item)
    empty_ledger = tmp_path / "empty_ledger"
    empty_ledger.mkdir()
    (empty_ledger / "misc.jsonl").write_text("\n" + json.dumps({"natural_key": {}, "values": {}}) + "\n", encoding="utf-8")
    _load_retracted_index(empty_ledger)
    assert get_current_corpus_bundle_version() != ""
    with pytest.raises(CommandError):
        call_command("repair_retracted_corpus_fields", "--rollback", run_id)

    # Restore item with empty old_provenance branch
    item_no_prov = CollectionItem.objects.create(
        workspace=ws, category="COIN", title="1999 Morgan", series="Morgan Dollar", year="1999", mintage=55555, specs_provenance={"mintage": "CORPUS"}
    )
    out_np = StringIO()
    call_command("repair_retracted_corpus_fields", "--ledger-dir", str(ledger_dir), "--workspace", str(ws.id), stdout=out_np)
    np_run = json.loads(out_np.getvalue())["run_id"]
    CorpusRepairEntry.objects.filter(run_id=np_run, item=item_no_prov).update(old_provenance="")
    call_command("repair_retracted_corpus_fields", "--rollback", np_run, stdout=StringIO())
