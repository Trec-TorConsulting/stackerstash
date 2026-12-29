"""Tests for kb-foundation-1-canonical-corpus."""

from __future__ import annotations

import importlib.util
import json
import re
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import call_command

from apps.catalog.canonical_loader import load_canonical_corpus_to_db
from apps.catalog.models import CollectionItem, StaticBanknoteSpec, StaticNumismaticSpec
from apps.catalog.reference_models import (
    CorpusAlias,
    CorpusEstimate,
    CorpusFieldSource,
    CorpusIssue,
    CorpusSource,
    CorpusType,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
VOCAB_PATH = REPO_ROOT / "data" / "corpus" / "vocabularies.json"


def _load_compiler():
    path = REPO_ROOT / "scripts" / "compile_static_corpus.py"
    spec = importlib.util.spec_from_file_location("compile_static_corpus", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _minimal_canonical_tables() -> dict[str, tuple[list[str], list[dict[str, str]]]]:
    src = {
        "source_id": "src_1",
        "publisher": "U.S. Mint",
        "title": "Mint Records",
        "locator": "https://www.usmint.gov/",
        "license": "PUBLIC_DOMAIN",
        "retrieval_date": "2026-12-29",
        "allow_storage": "true",
        "allow_redistribution": "true",
        "allow_offline": "true",
        "share_alike": "false",
        "attribution_text": "",
        "registered_reviewer": "tester",
    }
    issuer = {
        "issuer_id": "iss_1",
        "name": "United States",
        "iso_code": "US",
        "entity_kind": "SOVEREIGN",
        "year_start": "1792",
        "year_end": "",
        "parent_issuer_id": "",
        "source_id": "src_1",
        "citation_locator": "iss",
        "review_status": "REVIEWED",
        "reviewer": "tester",
        "review_date": "2026-12-29",
    }
    mint = {
        "mint_id": "mnt_cc",
        "issuer_id": "iss_1",
        "name": "Carson City Mint",
        "mint_mark": "CC",
        "city": "Carson City",
        "year_start": "1870",
        "year_end": "1893",
        "source_id": "src_1",
        "citation_locator": "cc",
        "review_status": "REVIEWED",
        "reviewer": "tester",
        "review_date": "2026-12-29",
    }
    ctype = {
        "type_id": "typ_morgan",
        "issuer_id": "iss_1",
        "asset_class": "COIN",
        "name": "Morgan Dollar",
        "denomination": "1 Dollar",
        "year_start": "1878",
        "year_end": "1921",
        "era": "",
        "is_aggregate": "false",
        "source_id": "src_1",
        "citation_locator": "typ",
        "review_status": "REVIEWED",
        "reviewer": "tester",
        "review_date": "2026-12-29",
    }
    spec = {
        "spec_id": "spc_morgan",
        "type_id": "typ_morgan",
        "year_start": "1878",
        "year_end": "1921",
        "metal_type": "SILVER",
        "fineness": "0.900",
        "composition": "90% Ag",
        "weight_g": "26.73",
        "weight_tolerance_g": "0.259",
        "diameter_mm": "38.1",
        "thickness_mm": "2.4",
        "width_mm": "",
        "height_mm": "",
        "edge_type": "Reeded",
        "size_class": "",
        "source_id": "src_1",
        "citation_locator": "spc",
        "review_status": "REVIEWED",
        "reviewer": "tester",
        "review_date": "2026-12-29",
    }
    issue = {
        "issue_id": "isu_1889cc",
        "type_id": "typ_morgan",
        "spec_id": "spc_morgan",
        "issuer_id": "iss_1",
        "mint_id": "mnt_cc",
        "asset_class": "COIN",
        "title": "1889-CC Morgan",
        "year": "1889",
        "year_start": "",
        "year_end": "",
        "inscribed_date": "",
        "strike_period": "",
        "is_bce": "false",
        "is_undated": "false",
        "mint_mark": "CC",
        "design": "",
        "finish": "BUSINESS",
        "variant_key": "",
        "language": "",
        "denomination": "1 Dollar",
        "mintage": "350000",
        "is_aggregate": "false",
        "catalog_numbers_json": "{}",
        "source_id": "src_1",
        "citation_locator": "1889-CC",
        "review_status": "REVIEWED",
        "reviewer": "tester",
        "review_date": "2026-12-29",
    }
    return {
        "sources": (list(src.keys()), [src]),
        "issuers": (list(issuer.keys()), [issuer]),
        "mints": (list(mint.keys()), [mint]),
        "types": (list(ctype.keys()), [ctype]),
        "specs": (list(spec.keys()), [spec]),
        "issues": (list(issue.keys()), [issue]),
        "estimates": ([], []),
        "aliases": ([], []),
        "field_sources": ([], []),
    }


class TestCanonicalValidationAndFiltering:
    def test_valid_baseline_and_docs_example_record_pass(self) -> None:
        comp = _load_compiler()
        comp.validate_canonical_corpus(_minimal_canonical_tables(), VOCAB_PATH)

        doc = (REPO_ROOT / "docs" / "corpus-model.md").read_text(encoding="utf-8")
        m = re.search(r"```json\n(.*?)\n```", doc, re.S)
        assert m is not None
        example = json.loads(m.group(1))
        ex_tables = {k: (list(v[0].keys()) if v else [], v) for k, v in example.items()}
        comp.validate_canonical_corpus(ex_tables, VOCAB_PATH)

    def test_collects_multiple_validation_errors_in_one_pass(self) -> None:
        comp = _load_compiler()
        t = _minimal_canonical_tables()
        # Add unregistered source, incomplete review, allow_storage=false, bad vocab
        t["sources"][1].append({
            **t["sources"][1][0],
            "source_id": "src_blocked",
            "license": "NOT_A_LICENSE",
            "allow_storage": "false",
        })
        t["issues"][1].append({
            **t["issues"][1][0],
            "issue_id": "isu_dup",
            "source_id": "src_missing",
            "review_status": "REVIEWED",
            "reviewer": "",
            "review_date": "bad-date",
        })
        with pytest.raises(ValueError) as exc_info:
            comp.validate_canonical_corpus(t, VOCAB_PATH)
        msg = str(exc_info.value)
        assert "unknown license" in msg
        assert "allow_storage=false" in msg
        assert "unregistered source_id" in msg
        assert "missing reviewer or ISO review_date" in msg
        assert "duplicate canonical issue identity" in msg

    @pytest.mark.parametrize(
        ("mutate", "expected"),
        [
            (lambda t: t["issues"][1][0].update({"year": "1850"}), "operating years"),
            (lambda t: t["issues"][1][0].update({"year": "1875", "mint_id": ""}), "date range"),
            (lambda t: t["issues"][1][0].update({"is_aggregate": "true"}), "aggregate record"),
            (lambda t: t["issues"][1][0].update({"denomination": "$1 / $5"}), "mixed denominations"),
            (lambda t: t["issues"][1][0].update({"finish": "BOGUS_FINISH"}), "unknown finish"),
            (lambda t: t["specs"][1][0].update({"metal_type": "GOLD", "weight_g": "1000", "width_mm": "10", "height_mm": "10", "thickness_mm": "10"}), "impossible bar volume"),
            (lambda t: t["estimates"][1].append({"estimate_id": "est_bad", "issue_id": "isu_1889cc", "estimate_kind": "SURVIVAL_TOTAL", "value": "999999", "estimator": "X", "estimate_date": "2026-12-29", "basis": "test", "source_id": "src_1", "citation_locator": "x", "review_status": "REVIEWED", "reviewer": "t", "review_date": "2026-12-29"}), "exceeds mintage"),
            (lambda t: t["aliases"][1].append({"alias_key": "bad", "canonical_id": "isu_missing", "entity_kind": "ISSUE", "reason": "x"}), "dangling canonical_id"),
            (lambda t: t["field_sources"][1].append({"record_id": "isu_missing", "field_name": "mintage", "source_id": "src_missing", "citation_locator": "x", "review_status": "REVIEWED", "reviewer": "t", "review_date": "2026-12-29"}), "dangling record_id"),
        ],
    )
    def test_each_domain_validation_rule_rejects(self, mutate, expected: str) -> None:
        comp = _load_compiler()
        t = _minimal_canonical_tables()
        mutate(t)
        with pytest.raises(ValueError, match=expected):
            comp.validate_canonical_corpus(t, VOCAB_PATH)

    def test_draft_exclusion_license_filtering_and_share_alike_separation(self) -> None:
        comp = _load_compiler()
        t = _minimal_canonical_tables()
        t["sources"][1].extend([
            {**t["sources"][1][0], "source_id": "src_srv", "allow_redistribution": "false", "allow_offline": "false"},
            {**t["sources"][1][0], "source_id": "src_sa", "license": "CC-BY-SA-4.0", "share_alike": "true", "attribution_text": "CC-BY-SA Attribution"},
        ])
        t["issues"][1].extend([
            {**t["issues"][1][0], "issue_id": "isu_draft", "variant_key": "draft", "review_status": "DRAFT"},
            {**t["issues"][1][0], "issue_id": "isu_srv", "variant_key": "srv", "source_id": "src_srv"},
            {**t["issues"][1][0], "issue_id": "isu_sa", "variant_key": "sa", "source_id": "src_sa"},
        ])
        pub, srv, sa, excl, lic_filt, attrs = comp._filter_publishable_canonical(t)
        assert [r["issue_id"] for r in pub["issues"]] == ["isu_1889cc"]
        assert [r["issue_id"] for r in srv["issues"]] == ["isu_srv"]
        assert [r["issue_id"] for r in sa["issues"]] == ["isu_sa"]
        assert excl == {"issues": 1}
        assert lic_filt == {"issues": 1}
        assert len(attrs) == 1 and "CC-BY-SA" in attrs[0]["attribution_text"]


@pytest.mark.django_db
class TestCanonicalDbApiAndBackfill:
    def test_nullable_fields_stay_empty_and_canonical_loader_api_backfill(self, api_client, user_a, tmp_path: Path) -> None:
        _user, ws, token = user_a

        # Nullable legacy model fields accept None / empty without defaulting to 0.999 / SMALL
        num = StaticNumismaticSpec.objects.create(ref_key="nullable_coin", title="Mystery Coin")
        assert num.purity is None
        assert num.weight_value is None
        assert num.fine_troy_oz is None
        assert num.metal_type == ""
        bn = StaticBanknoteSpec.objects.create(ref_key="nullable_note", title="Mystery Note")
        assert bn.size_class == ""

        # Loader handles missing dir cleanly (0 rows) and real canonical corpus
        assert load_canonical_corpus_to_db(tmp_path) == {}
        counts = load_canonical_corpus_to_db()
        assert counts["issues"] >= 1500
        assert CorpusSource.objects.exists()
        assert CorpusIssue.objects.exists()
        assert CorpusAlias.objects.filter(alias_key="us_ase_1986").exists()

        # Test DRAFT exclusion branch in loader
        (tmp_path / "sources.csv").write_text("source_id,publisher,title,locator,license,retrieval_date,allow_storage,allow_redistribution,allow_offline,share_alike,attribution_text,registered_reviewer\nsrc_t,Pub,Title,loc,PUBLIC_DOMAIN,2026-12-29,true,true,true,false,,rev\n", encoding="utf-8")
        (tmp_path / "issuers.csv").write_text("issuer_id,name,iso_code,entity_kind,year_start,year_end,parent_issuer_id,source_id,citation_locator,review_status,reviewer,review_date\niss_d,Draft,,,,, ,src_t,l,DRAFT,,\n", encoding="utf-8")
        (tmp_path / "mints.csv").write_text("mint_id,issuer_id,name,mint_mark,city,year_start,year_end,source_id,citation_locator,review_status,reviewer,review_date\nmnt_d,iss_d,M,M,C,,,src_t,l,DRAFT,,\n", encoding="utf-8")
        (tmp_path / "types.csv").write_text("type_id,issuer_id,asset_class,name,denomination,year_start,year_end,era,is_aggregate,source_id,citation_locator,review_status,reviewer,review_date\ntyp_d,iss_d,COIN,T,,,, ,false,src_t,l,DRAFT,,\n", encoding="utf-8")
        (tmp_path / "specs.csv").write_text("spec_id,type_id,year_start,year_end,metal_type,fineness,composition,weight_g,weight_tolerance_g,diameter_mm,thickness_mm,width_mm,height_mm,edge_type,size_class,source_id,citation_locator,review_status,reviewer,review_date\nspc_d,typ_d,,,,,,,,,,,,,src_t,l,DRAFT,,\n", encoding="utf-8")
        (tmp_path / "issues.csv").write_text("issue_id,type_id,spec_id,issuer_id,mint_id,asset_class,title,year,year_start,year_end,inscribed_date,strike_period,is_bce,is_undated,mint_mark,design,finish,variant_key,language,denomination,mintage,is_aggregate,catalog_numbers_json,source_id,citation_locator,review_status,reviewer,review_date\nisu_d,typ_d,,iss_d,,COIN,T,,,,,,,false,true,,,,,,,,{},src_t,l,DRAFT,,\n", encoding="utf-8")
        (tmp_path / "estimates.csv").write_text("estimate_id,issue_id,estimate_kind,value,estimator,estimate_date,basis,source_id,citation_locator,review_status,reviewer,review_date\nest_d,isu_d,SURVIVAL_TOTAL,10,E,2026-12-29,b,src_t,l,DRAFT,,\n", encoding="utf-8")
        draft_counts = load_canonical_corpus_to_db(tmp_path)
        assert draft_counts == {"sources": 1}

        # API resolves legacy alias + provenance + field overrides + estimates
        resp = api_client.get(
            "/api/v1/catalog/reference/issues/us_ase_1986",
            HTTP_AUTHORIZATION=f"Bearer {token}",
            HTTP_X_WORKSPACE_ID=str(ws.id),
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["canonical_issue_id"].startswith("isu_")
        assert body["provenance"]["review_date"] == "2026-12-29"
        assert body["alias_used"] == "us_ase_1986"

        # 404 on unknown
        resp404 = api_client.get(
            "/api/v1/catalog/reference/issues/does_not_exist_xyz",
            HTTP_AUTHORIZATION=f"Bearer {token}",
            HTTP_X_WORKSPACE_ID=str(ws.id),
        )
        assert resp404.status_code == 404

        # Check estimates & field_overrides serialization when present
        first_est = CorpusEstimate.objects.first()
        if first_est:
            alias_est = CorpusAlias.objects.filter(canonical_id=first_est.issue_id).first()
            if alias_est:
                r_est = api_client.get(
                    f"/api/v1/catalog/reference/issues/{alias_est.alias_key}",
                    HTTP_AUTHORIZATION=f"Bearer {token}",
                    HTTP_X_WORKSPACE_ID=str(ws.id),
                )
                assert r_est.status_code == 200
                assert r_est.json()["estimates"][0]["is_estimate"] is True
        first_fs = CorpusFieldSource.objects.first()
        assert first_fs is not None

        # Check type-level lookup
        some_type = CorpusType.objects.first()
        assert some_type is not None
        r_typ = api_client.get(
            f"/api/v1/catalog/reference/issues/{some_type.type_id}",
            HTTP_AUTHORIZATION=f"Bearer {token}",
            HTTP_X_WORKSPACE_ID=str(ws.id),
        )
        assert r_typ.status_code == 200
        assert r_typ.json()["entity_kind"] == "TYPE"

        # Backfill command (dry-run, exact issue, locked item preserved, type-only, missing/dangling/empty)
        type_alias = CorpusAlias.objects.filter(entity_kind="TYPE").first()
        assert type_alias is not None
        CorpusAlias.objects.create(alias_key="dangling_test_alias", canonical_id="isu_ghost", entity_kind="ISSUE", reason="test")

        it_issue = CollectionItem.objects.create(workspace=ws, category="COIN", title="1986 ASE", static_ref_key="us_ase_1986", is_locked=True, notes="Keep me")
        it_type = CollectionItem.objects.create(workspace=ws, category="COIN", title="Type Only", static_ref_key=type_alias.alias_key)
        CollectionItem.objects.create(workspace=ws, category="COIN", title="No Ref")
        CollectionItem.objects.create(workspace=ws, category="COIN", title="Unknown Ref", static_ref_key="no_such_alias")
        CollectionItem.objects.create(workspace=ws, category="COIN", title="Dangling Ref", static_ref_key="dangling_test_alias")

        dry_out = StringIO()
        call_command("backfill_canonical_item_links", "--dry-run", f"--workspace={ws.id}", stdout=dry_out)
        dry = json.loads(dry_out.getvalue())
        assert dry["linked_issue"] == 1 and dry["linked_type_only"] == 1

        apply_out = StringIO()
        call_command("backfill_canonical_item_links", f"--workspace={ws.id}", stdout=apply_out)
        it_issue.refresh_from_db()
        it_type.refresh_from_db()
        assert it_issue.canonical_issue_id.startswith("isu_")
        assert it_issue.notes == "Keep me"
        assert it_issue.is_locked is True
        assert it_type.canonical_issue_id == ""
        assert it_type.canonical_type_id == type_alias.canonical_id

        # Second run is a clean idempotent no-op
        noop_out = StringIO()
        call_command("backfill_canonical_item_links", f"--workspace={ws.id}", stdout=noop_out)
        assert json.loads(noop_out.getvalue())["unchanged"] == 5
