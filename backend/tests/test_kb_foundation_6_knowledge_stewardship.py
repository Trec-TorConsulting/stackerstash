"""Tests for kb-foundation-6-knowledge-browser-and-stewardship."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.catalog.collection_learning import maybe_promote
from apps.catalog.collection_models import CollectionLearning, CollectionPack
from apps.catalog.knowledge_service import (
    browse_knowledge,
    export_approved_proposals,
    get_issue_detail,
    list_overdue_feeds,
    load_care_guides,
    load_glossary,
    review_correction_report,
    run_intake_feed,
    sanitize_proposal_payload,
    search_knowledge,
    submit_correction_report,
)
from apps.catalog.models import CollectionItem
from apps.catalog.reference_models import (
    CorpusEstimate,
    CorpusIssue,
    CorpusIssuer,
    CorpusSource,
    CorpusSpec,
    CorpusType,
)
from apps.catalog.stewardship_models import (
    CorpusChangeProposal,
    CorpusCorrectionReport,
    CorpusIntakeFeed,
    CorpusSuppression,
)


def _seed_issue():
    src = CorpusSource.objects.create(source_id="SRC_KB6", title="US Mint", license="CC0-1.0")
    issuer = CorpusIssuer.objects.create(issuer_id="US", name="United States", source=src)
    ctype = CorpusType.objects.create(
        type_id="US_LINCOLN",
        issuer=issuer,
        asset_class="COIN",
        name="Lincoln Cent",
        denomination="1 Cent",
        year_start=1909,
        year_end=2025,
        source=src,
    )
    spec = CorpusSpec.objects.create(
        spec_id="SPEC_LINCOLN_CU",
        corpus_type=ctype,
        metal_type="COPPER",
        composition="95% copper",
        weight_g=Decimal("3.11"),
        diameter_mm=Decimal("19.05"),
        thickness_mm=Decimal("1.55"),
        edge_type="Plain",
        source=src,
    )
    issue = CorpusIssue.objects.create(
        issue_id="US_LINCOLN_1909_S",
        corpus_type=ctype,
        spec=spec,
        issuer=issuer,
        asset_class="COIN",
        year=1909,
        mint_mark="S",
        denomination="1 Cent",
        title="1909-S Lincoln Cent",
        mintage=1825000,
        source=src,
        review_date=timezone.now().date(),
    )
    CorpusEstimate.objects.create(
        estimate_id="EST_LINCOLN_1909S",
        issue=issue,
        estimate_kind="SURVIVAL_TOTAL",
        value=20000,
        estimator="Test",
        source=src,
    )
    return issue


@pytest.mark.django_db
class TestGlossaryAndCareGuides:
    def test_glossary_covers_ui_abbreviations_and_multi_domain(self):
        required = {"OGH", "DMPL", "FS", "FB", "FBL", "EPQ", "PPQ", "VAM", "PMD", "ASW", "AGW", "LBMA", "PCGS", "NGC", "PMG", "PVC", "CAC"}
        all_rows = load_glossary()
        terms = {r["term"] for r in all_rows}
        assert required.issubset(terms)
        assert len([r for r in load_glossary(query="FS") if r["term"] == "FS"]) >= 2
        assert load_glossary(domain="PAPER")
        assert not load_glossary(query="zzz_no_match_zzz")

    def test_care_guides_link_by_metal_and_warn_against_cleaning(self):
        copper = load_care_guides(category="COIN", metal="COPPER")
        assert any("Copper" in g["title"] for g in copper)
        for guide in load_care_guides():
            joined = " ".join(guide["steps"]).lower()
            assert "do not" in joined or "avoid" in joined or "never" in joined or "leave" in joined


@pytest.mark.django_db
class TestBrowseSearchAndIsolation:
    def test_search_browse_detail_suppression_and_vault_isolation(self, api_client, user_a, user_b):
        issue = _seed_issue()
        _, ws_a, token_a = user_a
        _, ws_b, _ = user_b
        CollectionItem.objects.create(
            workspace=ws_a, title="1909-S Lincoln", category="COIN", canonical_issue_id=issue.issue_id
        )
        CollectionItem.objects.create(
            workspace=ws_b, title="1909-S Other Vault", category="COIN", canonical_issue_id=issue.issue_id
        )

        # Service layer assertions
        res = search_knowledge(q="1909-S", category="COIN", issuer="United States", year=1909, metal="COPPER")
        assert res["total"] == 1
        assert browse_knowledge()["level"] == "categories"
        assert browse_knowledge(category="COIN")["level"] == "issuers"
        assert browse_knowledge(issuer_id="US")["level"] == "types"
        assert browse_knowledge(type_id="US_LINCOLN")["level"] == "issues"

        detail = get_issue_detail(issue.issue_id, workspace=ws_a)
        assert detail is not None
        assert detail["vault_holding_count"] == 1  # ws_b NOT counted
        assert detail["estimates"][0]["is_estimate"] is True
        assert detail["facts"]["mintage"] == 1825000
        assert get_issue_detail("NO_SUCH", workspace=ws_a) is None

        # Field suppression removes field immediately
        CorpusSuppression.objects.create(
            record_type="ISSUE", record_id=issue.issue_id, field_name="mintage", reason="audit", active=True
        )
        assert "mintage" not in get_issue_detail(issue.issue_id, workspace=ws_a)["facts"]

        # Whole-record suppression hides issue from search and detail
        CorpusSuppression.objects.create(
            record_type="ISSUE", record_id=issue.issue_id, field_name="", reason="retracted", active=True
        )
        assert search_knowledge(q="1909-S")["total"] == 0
        assert get_issue_detail(issue.issue_id, workspace=ws_a) is None

        headers = {"HTTP_AUTHORIZATION": f"Bearer {token_a}"}
        assert api_client.get("/api/v1/catalog/reference/knowledge/search?q=1909", **headers).status_code == 200
        assert api_client.get("/api/v1/catalog/reference/knowledge/browse", **headers).status_code == 200
        assert api_client.get(f"/api/v1/catalog/reference/knowledge/issues/{issue.issue_id}", **headers).status_code == 404
        assert api_client.get("/api/v1/catalog/reference/knowledge/glossary?q=OGH", **headers).status_code == 200
        assert api_client.get("/api/v1/catalog/reference/knowledge/care-guides?category=COIN", **headers).status_code == 200
        # Ensure Schema import check / non-suppressed detail not needed; cover empty/false branches cleanly
        assert load_care_guides(category="PAPER", metal="COPPER") == []


@pytest.mark.django_db
class TestStewardshipAndLearnedProposals:
    def test_maybe_promote_creates_proposal_not_static_pack(self):
        row = CollectionLearning.objects.create(
            cache_key="set:test-modern",
            kind=CollectionLearning.Kind.SET,
            set_key="test-modern",
            confidence=Decimal("0.99"),
            distinct_vault_hits=5,
            payload_json={
                "name": "Test Modern Set",
                "slots": [{"slot_key": "2024-p", "label": "2024-P"}],
                "workspace_id": "secret",
                "price": 100,
            },
        )
        prop = maybe_promote(row)
        assert isinstance(prop, CorpusChangeProposal)
        assert prop.status == CorpusChangeProposal.Status.PENDING
        assert "workspace_id" not in prop.payload_json
        assert "price" not in prop.payload_json
        assert not CollectionPack.objects.filter(set_key="test-modern").exists()
        assert maybe_promote(row).id == prop.id

        assert sanitize_proposal_payload({"a": 1, "user_id": "x"}) == {"a": 1}

    def test_reports_review_export_suppression_permissions_and_feeds(self, api_client, user_a, user_b):
        alice, _, token_a = user_a
        bob, _, token_b = user_b

        r = submit_correction_report(
            reporter=alice, record_id="US_LINCOLN_1909_S", field_name="mintage", description="Check Mint report"
        )
        assert r.status == CorpusCorrectionReport.Status.OPEN
        with pytest.raises(ValueError, match="limit"):
            submit_correction_report(
                reporter=alice, record_id="X", description="too many", daily_limit=1
            )

        with pytest.raises(ValueError, match="Invalid decision"):
            review_correction_report(r, reviewer=bob, decision="BOGUS")

        review_correction_report(r, reviewer=bob, decision="ACCEPTED", note="Verified against Mint table")
        exported = export_approved_proposals()
        assert len(exported) == 1
        assert exported[0]["source_ref"] == "US_LINCOLN_1909_S"

        # Intake feed success & failure
        feed = CorpusIntakeFeed.objects.create(feed_key="us_mint_monthly", name="US Mint Monthly", cadence_days=30)
        assert run_intake_feed(feed, [{"record_id": "M-1", "mintage": 1000}])["status"] == "OK"
        assert run_intake_feed(feed, error="timeout")["status"] == "ERROR"
        feed.next_review_due = timezone.now() - timedelta(days=1)
        feed.save(update_fields=["next_review_due"])
        assert any(f["feed_key"] == "us_mint_monthly" for f in list_overdue_feeds())

        # API permissions & visibility isolation
        h_a = {"HTTP_AUTHORIZATION": f"Bearer {token_a}"}
        h_b = {"HTTP_AUTHORIZATION": f"Bearer {token_b}"}
        assert len(api_client.get("/api/v1/catalog/reference/stewardship/reports", **h_a).json()["items"]) == 1
        assert len(api_client.get("/api/v1/catalog/reference/stewardship/reports", **h_b).json()["items"]) == 0
        assert api_client.get("/api/v1/catalog/reference/stewardship/proposals/export", **h_b).status_code == 403
        assert api_client.get("/api/v1/catalog/reference/stewardship/feeds/overdue", **h_b).status_code == 403

        bob.is_staff = True
        bob.save(update_fields=["is_staff"])
        assert api_client.get("/api/v1/catalog/reference/stewardship/proposals/export", **h_b).status_code == 200
        assert api_client.get("/api/v1/catalog/reference/stewardship/feeds/overdue", **h_b).status_code == 200
        assert api_client.post(
            "/api/v1/catalog/reference/stewardship/suppressions",
            data={"record_id": "US_LINCOLN_1909_S", "reason": "urgent fix"},
            content_type="application/json",
            **h_b,
        ).status_code == 200
