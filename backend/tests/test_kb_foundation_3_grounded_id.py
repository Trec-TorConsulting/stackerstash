"""Tests for kb-foundation-3-corpus-grounded-identification."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.catalog.models import CollectionItem
from apps.catalog.reference_models import (
    CorpusEstimate,
    CorpusIssue,
    CorpusIssuer,
    CorpusSource,
    CorpusSpec,
    CorpusType,
    StaticBanknoteSpec,
    StaticCardSpec,
    StaticNumismaticSpec,
)
from apps.valuation.ai_gate import coverage_gaps, quote_has_market_value
from apps.vision.cache import invalidate_legacy_identification_cache
from apps.vision.grounding import (
    CATALOG_ONLY_FIELDS,
    OBSERVATION_SCHEMA_KEYS,
    apply_corpus_facts_to_candidate,
    audit_prompt_for_embedded_catalogs,
    format_candidates_context,
    get_candidate_limit,
    is_corpus_grounded_enabled,
    resolve_from_observations,
    retrieve_corpus_candidates,
    validate_candidate_selection,
)
from apps.vision.models import (
    IdentificationFallbackDailyRollup,
    IdentificationFallbackEvent,
    ImageIdentificationCache,
)
from apps.vision.services import IDENTIFICATION_PROMPT, OLLAMA_IDENTIFICATION_PROMPT
from apps.vision.telemetry import (
    build_fallback_backlog_report,
    purge_expired_fallback_events,
    record_fallback_event,
    rollup_fallback_events,
)


@pytest.mark.django_db
class TestPromptAuditAndSchemas:
    def test_observation_schema_excludes_catalog_only_fields(self):
        assert OBSERVATION_SCHEMA_KEYS.isdisjoint(CATALOG_ONLY_FIELDS - {"gross_weight_grams", "fine_troy_oz"})
        assert "mintage" not in OBSERVATION_SCHEMA_KEYS
        assert "diameter_mm" not in OBSERVATION_SCHEMA_KEYS
        assert "composition" not in OBSERVATION_SCHEMA_KEYS
        assert "designer" not in OBSERVATION_SCHEMA_KEYS

    def test_static_prompts_contain_no_embedded_catalog_tables(self):
        assert audit_prompt_for_embedded_catalogs(IDENTIFICATION_PROMPT) == []
        assert audit_prompt_for_embedded_catalogs(OLLAMA_IDENTIFICATION_PROMPT) == []

    def test_prompt_audit_detects_seeded_catalog_table(self):
        bad = "Goldback weights: 1/4 = 0.00025 ozt, 1/2 = 0.0005 ozt"
        assert "goldback_weight_table" in audit_prompt_for_embedded_catalogs(bad)

    def test_feature_switch_and_limit(self, settings):
        settings.CORPUS_GROUNDED_IDENTIFY_ENABLED = True
        settings.CORPUS_CANDIDATE_LIMIT = 5
        assert is_corpus_grounded_enabled() is True
        assert get_candidate_limit() == 5
        settings.CORPUS_CANDIDATE_LIMIT = "invalid"
        assert get_candidate_limit() == 8


@pytest.mark.django_db
class TestRetrievalSelectionAndCorpusFacts:
    def _seed_canonical(self):
        src = CorpusSource.objects.create(
            source_id="SRC_TEST",
            title="Test Source",
            license="CC0-1.0",
        )
        issuer = CorpusIssuer.objects.create(issuer_id="US", name="United States", source=src)
        ctype = CorpusType.objects.create(
            type_id="US_MORGAN",
            issuer=issuer,
            asset_class="COIN",
            name="Morgan Silver Dollar",
            denomination="$1",
            year_start=1878,
            year_end=1921,
            source=src,
        )
        spec = CorpusSpec.objects.create(
            spec_id="SPEC_MORGAN",
            corpus_type=ctype,
            composition="90% silver, 10% copper",
            weight_g=Decimal("26.73"),
            diameter_mm=Decimal("38.10"),
            thickness_mm=Decimal("2.40"),
            edge_type="Reeded",
            source=src,
        )
        issue = CorpusIssue.objects.create(
            issue_id="US_MORGAN_1893_S",
            corpus_type=ctype,
            spec=spec,
            issuer=issuer,
            asset_class="COIN",
            year=1893,
            mint_mark="S",
            denomination="$1",
            title="1893-S Morgan Silver Dollar",
            mintage=100000,
            source=src,
        )
        CorpusEstimate.objects.create(
            estimate_id="EST_MORGAN_1893_S",
            issue=issue,
            estimate_kind="SURVIVAL_TOTAL",
            value=10000,
            estimator="Test Estimator",
            source=src,
        )
        return issue

    def test_retrieve_canonical_fuzzy_year_and_visual_fusion(self):
        self._seed_canonical()
        cands = retrieve_corpus_candidates(
            ocr_text="MROGAN DOLAR 1893 LIBERTY",
            hints={"year": "1893", "denomination": "$1", "country": "United States"},
            category="COIN",
            visual_scores={"US_MORGAN_1893_S": 0.9},
            limit=5,
        )
        assert cands and cands[0]["issue_id"] == "US_MORGAN_1893_S"
        ctx = format_candidates_context(cands)
        assert "US_MORGAN_1893_S" in ctx
        assert format_candidates_context([]) == ""
        assert retrieve_corpus_candidates(ocr_text="", hints={}) == []

        # Conflicting year demotes/excludes candidate
        bad_year = retrieve_corpus_candidates(
            ocr_text="Morgan Dollar 1999",
            hints={"year": "1999", "denomination": "$1"},
        )
        assert not bad_year or bad_year[0]["score"] < cands[0]["score"]

    def test_retrieve_static_fallbacks(self):
        StaticNumismaticSpec.objects.create(
            ref_key="st_lincoln_1909_s",
            item_kind="COIN",
            title="1909-S Lincoln Cent",
            series="Lincoln Cent",
            country="United States",
            denomination="1 Cent",
            year_start=1909,
            year_end=1909,
            mintage=1825000,
            composition="95% copper",
            diameter_mm=Decimal("19.05"),
            thickness_mm=Decimal("1.55"),
            edge_type="Plain",
            gross_weight_grams=Decimal("3.11"),
            fine_troy_oz=Decimal("0"),
        )
        StaticBanknoteSpec.objects.create(
            ref_key="bn_us_1_1957",
            title="1957 $1 Silver Certificate",
            country="United States",
            denomination="$1",
            friedberg_number="Fr.1619",
        )
        StaticCardSpec.objects.create(
            ref_key="card_base1_4",
            card_game="Pokemon",
            set_name="Base Set",
            set_code="base1",
            card_number="4",
            card_name="Charizard",
            release_year=1999,
        )
        assert any(
            c["issue_id"] == "st_lincoln_1909_s"
            for c in retrieve_corpus_candidates(ocr_text="1909 Lincoln Cent", hints={"year": "1909"})
        )
        assert any(
            c["issue_id"] == "bn_us_1_1957"
            for c in retrieve_corpus_candidates(ocr_text="Silver Certificate $1")
        )
        assert any(
            c["issue_id"] == "card_base1_4"
            for c in retrieve_corpus_candidates(ocr_text="Charizard Base Set 4")
        )

        # Static fact application strips AI-supplied catalog facts
        filled = apply_corpus_facts_to_candidate(
            {"title": "1909-S Lincoln Cent", "mintage": 999999999, "designer": "AI Guess"},
            "st_lincoln_1909_s",
        )
        assert filled["mintage"] == 1825000
        assert "designer" not in filled
        assert filled["in_catalog"] is True

    def test_validate_selection_and_two_step_resolution(self):
        issue = self._seed_canonical()
        offered = [
            {
                "issue_id": issue.issue_id,
                "year_start": 1893,
                "year_end": 1893,
                "title": issue.title,
            }
        ]
        assert (
            validate_candidate_selection({"selected_issue_id": "US_MORGAN_1893_S"}, offered_candidates=offered, observed_year=1893)[
                "status"
            ]
            == "SELECTED"
        )
        assert (
            validate_candidate_selection({"selected_issue_id": "FAKE_ID"}, offered_candidates=offered)["status"]
            == "REJECTED_INVENTED"
        )
        assert (
            validate_candidate_selection(
                {"selected_issue_id": "US_MORGAN_1893_S"}, offered_candidates=offered, observed_year=1921
            )["status"]
            == "REJECTED_CONTRADICTION"
        )
        assert (
            validate_candidate_selection({"shortlist_issue_ids": ["US_MORGAN_1893_S"]}, offered_candidates=offered)["status"]
            == "SHORTLIST"
        )
        assert validate_candidate_selection({}, offered_candidates=offered)["status"] == "NOT_IN_CATALOG"

        res = resolve_from_observations(
            {"title": "Morgan Silver Dollar", "year": "1893", "denomination": "$1", "country": "United States"}
        )
        assert res["status"] == "SELECTED"
        assert res["selected_issue_id"] == "US_MORGAN_1893_S"

        empty = resolve_from_observations({"title": "Springfield Arcade Token", "year": "1978"})
        assert empty["status"] == "NOT_IN_CATALOG"

        applied = apply_corpus_facts_to_candidate(
            {"title": "1893-S Morgan Dollar", "mintage": 123, "designer": "AI"},
            "US_MORGAN_1893_S",
            offered_candidates=offered,
        )
        assert applied["mintage"] == 100000
        assert applied["composition"] == "90% silver, 10% copper"
        assert "designer" not in applied
        assert applied["estimates"][0]["estimate_kind"] == "SURVIVAL_TOTAL"

        missing = apply_corpus_facts_to_candidate({"title": "Unknown Medal", "label_catalog_number": "LBL-1"}, "")
        assert missing["not_in_catalog"] is True
        assert missing["label_catalog_number"] == "LBL-1"

        nonexistent = apply_corpus_facts_to_candidate({"title": "Ghost"}, "DOES_NOT_EXIST")
        assert nonexistent["not_in_catalog"] is True


@pytest.mark.django_db
class TestAiGateCacheTelemetryAndApi:
    def test_empty_specs_do_not_open_ai_gap(self, user_a, monkeypatch):
        import builtins

        _, workspace, _ = user_a
        item = CollectionItem.objects.create(
            workspace=workspace,
            title="2024 Silver Eagle",
            category=CollectionItem.Category.COIN,
            grading_service=CollectionItem.GradingService.PCGS,
            grade="MS70",
            collectibility_tier="BULLION",
            hold_outlook="Liquid sovereign bullion.",
            valuation_drivers=["Spot linked"],
        )
        gaps = coverage_gaps(item, non_melt_quotes=[{"market_value": "35.00"}])
        assert "specs" not in gaps
        assert gaps == set()
        assert quote_has_market_value({"market_value": "not-a-number"}) is False
        assert quote_has_market_value(None) is False

        # User-locked raw grade closes the grade gap
        raw_item = CollectionItem.objects.create(
            workspace=workspace,
            title="1921 Morgan Dollar",
            category=CollectionItem.Category.COIN,
            estimated_grade="MS63",
            specs_provenance={"estimated_grade": "USER"},
        )
        raw_gaps = coverage_gaps(raw_item, non_melt_quotes=[{"market_value": "55.00"}])
        assert "grade" not in raw_gaps
        assert "narrative" in raw_gaps
        assert "grade" not in coverage_gaps(raw_item, non_melt_quotes=[{"market_value": "55.00"}], photo_grade_hit=True)

        real_import = builtins.__import__

        def _fail_narrative(name, *args, **kwargs):
            if name == "apps.valuation.narrative":
                raise ImportError("simulated missing narrative")
            return real_import(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", _fail_narrative)
        assert "narrative" in coverage_gaps(raw_item, non_melt_quotes=[{"market_value": "55.00"}], photo_grade_hit=True)

    def test_invalidate_legacy_identification_cache(self, user_a):
        _, workspace, _ = user_a
        ImageIdentificationCache.objects.create(
            workspace=workspace,
            sha256="a" * 64,
            parsed_candidate={"title": "Legacy"},
        )
        ImageIdentificationCache.objects.create(
            workspace=workspace,
            sha256="b" * 64,
            parsed_candidate={"title": "Grounded", "_corpus_grounded": True},
        )
        assert invalidate_legacy_identification_cache(workspace) == 1
        assert ImageIdentificationCache.objects.filter(workspace=workspace).count() == 1

    def test_telemetry_excludes_pii_rolls_up_purges_and_reports(self, api_client, user_a):
        user, _, token = user_a
        ev = record_fallback_event(
            resolving_stage="VISION_AI",
            escalation_reasons=["unreadable_mint_mark"],
            category="COIN",
            best_candidate_type="US_MORGAN",
            missing_fields=["designer"],
            corpus_grounded=True,
            image=b"secret-bytes",
            user_id="user-123",
            workspace_id="ws-123",
            serial_number="SN-999",
            cert_number="12345678",
        )
        assert not hasattr(ev, "user_id")
        assert not hasattr(ev, "serial_number")

        old_ev = IdentificationFallbackEvent.objects.create(
            resolving_stage="OCR",
            category="PAPER",
            escalation_reasons=["missing_issue"],
        )
        IdentificationFallbackEvent.objects.filter(id=old_ev.id).update(
            created_at=timezone.now() - timedelta(days=200)
        )
        assert rollup_fallback_events() >= 1
        assert IdentificationFallbackDailyRollup.objects.count() >= 1
        assert purge_expired_fallback_events(180) == 1

        report = build_fallback_backlog_report(days=7)
        assert report["total_events"] == 1
        assert report["by_reason"][0]["reason"] == "unreadable_mint_mark"
        assert report["by_missing_field"][0]["field"] == "designer"

        # Access control on operator endpoint
        headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
        resp_forbidden = api_client.get("/api/v1/vision/telemetry/backlog?days=7", **headers)
        assert resp_forbidden.status_code == 403

        user.is_staff = True
        user.save(update_fields=["is_staff"])
        resp_ok = api_client.get("/api/v1/vision/telemetry/backlog?days=7", **headers)
        assert resp_ok.status_code == 200
        assert resp_ok.json()["total_events"] == 1
