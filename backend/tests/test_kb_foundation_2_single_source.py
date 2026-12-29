"""Tests for kb-foundation-2-single-source-corpus."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from apps.catalog.canonical_loader import sync_canonical_corpus_lossless
from apps.catalog.collection_completeness import load_corpus_set_templates, seed_core_collection_packs
from apps.catalog.collection_models import CollectionPack
from apps.catalog.corpus_runtime import clear_corpus_runtime_cache, load_compiled_chunk
from apps.catalog.goldback import load_goldback_corpus_rules
from apps.catalog.reference_catalog import load_cards_ocr_rules
from apps.catalog.reference_data.constants import load_metallurgy_specs_corpus
from apps.catalog.reference_data.storage_fit import load_storage_fit_corpus
from apps.catalog.reference_data.value_drivers import load_us_series_corpus
from apps.catalog.reference_models import (
    CorpusAlias,
    CorpusEstimate,
    CorpusIssue,
    CorpusIssuer,
    CorpusSource,
    CorpusSpec,
    CorpusType,
    StaticNumismaticSpec,
)
from apps.catalog.spot_checks import load_pmd_rules

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_compiler():
    path = REPO_ROOT / "scripts" / "compile_static_corpus.py"
    spec = importlib.util.spec_from_file_location("compile_static_corpus", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestSingleSourceCompilerGuards:
    def test_reproducible_build_and_manifest_derivation(self, tmp_path: Path) -> None:
        comp = _load_compiler()
        b1 = tmp_path / "b1"
        b2 = tmp_path / "b2"
        c1 = tmp_path / "c1"
        c2 = tmp_path / "c2"
        m1 = comp.compile_corpus(build_dir=b1, compiled_dir=c1, check_drift=True)
        m2 = comp.compile_corpus(build_dir=b2, compiled_dir=c2, check_drift=True)
        assert m1["sqlite"]["gzip_sha256"] == m2["sqlite"]["gzip_sha256"]
        assert m1["tables"] == m2["tables"]
        assert "dealer_rules" not in m1["tables"]
        assert m1["total_rows"] == sum(v["row_count"] for k, v in m1["chunks"].items() if not k.startswith("share_alike_"))

    def test_orphan_table_rejected(self) -> None:
        comp = _load_compiler()
        with pytest.raises(ValueError, match="orphan_tbl"):
            comp.validate_table_consumers([{"name": "orphan_tbl", "consumers": []}])

    def test_drift_check_fails_on_modified_file(self, tmp_path: Path) -> None:
        comp = _load_compiler()
        f = tmp_path / "certRules.json"
        f.write_text('{"tampered": true}\n', encoding="utf-8")
        drifted = comp.check_generated_client_drift({f: b'{"clean": true}\n'})
        assert drifted == [str(f)]


class TestCorpusRuntimeConsumers:
    def test_all_surviving_tables_have_working_consumers(self, tmp_path: Path) -> None:
        clear_corpus_runtime_cache()
        assert load_compiled_chunk("does_not_exist_chunk", chunks_dir=tmp_path) == []
        obj_file = tmp_path / "not_a_list.json"
        obj_file.write_text('{"a": 1}', encoding="utf-8")
        assert load_compiled_chunk("not_a_list", chunks_dir=tmp_path) == []

        assert len(load_pmd_rules()) > 0
        assert len(load_cards_ocr_rules()) > 0
        assert len(load_storage_fit_corpus()) > 0
        assert len(load_metallurgy_specs_corpus()) > 0
        assert len(load_us_series_corpus()) > 0
        assert len(load_goldback_corpus_rules()) > 0
        assert len(load_corpus_set_templates()) > 0

        # Dynamic corpus change reflected without code change
        sf_file = tmp_path / "storage_fit.json"
        sf_file.write_text(json.dumps([{"id": "SF-NEW", "label": "Custom Capsule 42mm"}]), encoding="utf-8")
        clear_corpus_runtime_cache()
        assert load_storage_fit_corpus(chunks_dir=tmp_path)[0]["label"] == "Custom Capsule 42mm"


@pytest.mark.django_db
class TestLosslessSyncAndSetTemplates:
    def test_world_coin_update_survival_mapping_and_atomic_rollback(self, tmp_path: Path) -> None:
        (tmp_path / "sources.csv").write_text("source_id,publisher,title,locator,license,retrieval_date,allow_storage,allow_redistribution,allow_offline,share_alike,attribution_text,registered_reviewer\nsrc_1,RCM,Spec,loc,PUBLIC_DOMAIN,2026-12-29,true,true,true,false,,rev\n", encoding="utf-8")
        (tmp_path / "issuers.csv").write_text("issuer_id,name,iso_code,entity_kind,year_start,year_end,parent_issuer_id,source_id,citation_locator,review_status,reviewer,review_date\niss_ca,Canada,CA,SOVEREIGN,1858,,,src_1,l,REVIEWED,rev,2026-12-29\n", encoding="utf-8")
        (tmp_path / "mints.csv").write_text("mint_id,issuer_id,name,mint_mark,city,year_start,year_end,source_id,citation_locator,review_status,reviewer,review_date\n", encoding="utf-8")
        (tmp_path / "types.csv").write_text("type_id,issuer_id,asset_class,name,denomination,year_start,year_end,era,is_aggregate,source_id,citation_locator,review_status,reviewer,review_date\ntyp_ml,iss_ca,COIN,Silver Maple Leaf,5 Dollars,1988,2026,,false,src_1,l,REVIEWED,rev,2026-12-29\n", encoding="utf-8")
        (tmp_path / "specs.csv").write_text("spec_id,type_id,year_start,year_end,metal_type,fineness,composition,weight_g,weight_tolerance_g,diameter_mm,thickness_mm,width_mm,height_mm,edge_type,size_class,source_id,citation_locator,review_status,reviewer,review_date\nspc_ml,typ_ml,1988,2026,SILVER,0.9999,99.99% Ag,31.103,,38.0,3.29,,,Reeded,,src_1,l,REVIEWED,rev,2026-12-29\n", encoding="utf-8")
        (tmp_path / "issues.csv").write_text(
            "issue_id,type_id,spec_id,issuer_id,mint_id,asset_class,title,year,year_start,year_end,inscribed_date,strike_period,is_bce,is_undated,mint_mark,design,finish,variant_key,language,denomination,mintage,is_aggregate,catalog_numbers_json,source_id,citation_locator,review_status,reviewer,review_date\n"
            "isu_ml,typ_ml,spc_ml,iss_ca,,COIN,2020 Silver Maple,2020,,,2020,,false,false,,,BUSINESS,,,5 Dollars,1000000,false,{},src_1,l,REVIEWED,rev,2026-12-29\n"
            "isu_bn,typ_ml,spc_ml,iss_ca,,BANKNOTE,Test Note,,,,2020,,false,false,,,,,,5 Dollars,,true,{},src_1,l,REVIEWED,rev,2026-12-29\n"
            "isu_tc,typ_ml,,iss_ca,,TRADING_CARD,Test Card,,,,2020,,false,true,,Charizard,NORMAL,bs:4,en,,,false,\"{\"\"set_code\"\":\"\"BS\"\",\"\"card_number\"\":\"\"4\"\"}\",src_1,l,REVIEWED,rev,2026-12-29\n",
            encoding="utf-8",
        )
        # SURVIVAL_MS must NOT map to survival_estimate_ms65!
        (tmp_path / "estimates.csv").write_text(
            "estimate_id,issue_id,estimate_kind,value,estimator,estimate_date,basis,source_id,citation_locator,review_status,reviewer,review_date\n"
            "est_1,isu_ml,SURVIVAL_MS,50000,Est,2026-12-29,b,src_1,l,REVIEWED,rev,2026-12-29\n"
            "est_2,isu_ml,SURVIVAL_TOTAL,100000,Est,2026-12-29,b,src_1,l,REVIEWED,rev,2026-12-29\n",
            encoding="utf-8",
        )
        (tmp_path / "aliases.csv").write_text("alias_key,canonical_id,entity_kind,reason\nca_maple_2020,isu_ml,ISSUE,test\n", encoding="utf-8")
        (tmp_path / "field_sources.csv").write_text("record_id,field_name,source_id,citation_locator,review_status,reviewer,review_date\n", encoding="utf-8")

        counts = sync_canonical_corpus_lossless(tmp_path)
        assert counts["static_numismatic"] == 1
        assert counts["static_banknote"] == 1
        assert counts["static_card"] == 1

        proj = StaticNumismaticSpec.objects.get(ref_key="ca_maple_2020")
        assert proj.country == "Canada"
        assert proj.metal_type == "SILVER"
        assert str(proj.diameter_mm) == "38.00"
        assert proj.year_start == 2020
        assert proj.survival_estimate_total == 100000
        assert proj.survival_estimate_ms65 is None  # SURVIVAL_MS != MS65!

        # Update published value -> next sync overwrites served value
        (tmp_path / "issues.csv").write_text(
            (tmp_path / "issues.csv").read_text(encoding="utf-8").replace("2020 Silver Maple", "2020 Canadian Silver Maple"),
            encoding="utf-8",
        )
        sync_canonical_corpus_lossless(tmp_path)
        proj.refresh_from_db()
        assert proj.title == "2020 Canadian Silver Maple"

        # Atomic rollback on mid-sync failure leaves prior version intact
        (tmp_path / "estimates.csv").write_text(
            "estimate_id,issue_id,estimate_kind,value,estimator,estimate_date,basis,source_id,citation_locator,review_status,reviewer,review_date\n"
            "est_bad,isu_ml,SURVIVAL_MS,NOT_AN_INT,Est,2026-12-29,b,src_1,l,REVIEWED,rev,2026-12-29\n",
            encoding="utf-8",
        )
        (tmp_path / "issues.csv").write_text(
            (tmp_path / "issues.csv").read_text(encoding="utf-8").replace("2020 Canadian Silver Maple", "BROKEN MID SYNC"),
            encoding="utf-8",
        )
        with pytest.raises(ValueError):
            sync_canonical_corpus_lossless(tmp_path)
        proj.refresh_from_db()
        assert proj.title == "2020 Canadian Silver Maple"

        # Corpus set templates loaded into CollectionPack
        seed_core_collection_packs()
        assert CollectionPack.objects.filter(set_key__startswith="corpus-").exists()

        # Verify model sanity
        assert CorpusSource.objects.filter(source_id="src_1").exists()
        assert CorpusIssuer.objects.filter(issuer_id="iss_ca").exists()
        assert CorpusType.objects.filter(type_id="typ_ml").exists()
        assert CorpusSpec.objects.filter(spec_id="spc_ml").exists()
        assert CorpusIssue.objects.filter(issue_id="isu_ml").exists()
        assert CorpusEstimate.objects.filter(estimate_id="est_1").exists()
        assert CorpusAlias.objects.filter(alias_key="ca_maple_2020").exists()
