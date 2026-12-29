from __future__ import annotations

from datetime import UTC, datetime
from unittest import mock

import pytest

from apps.catalog.collection_completeness import (
    build_collection_completeness,
    seed_core_collection_packs,
)
from apps.catalog.collection_learning import (
    PROMOTE_MIN_CONFIDENCE,
    PROMOTE_MIN_VAULT_HITS,
    assert_clean_payload,
    lookup_learning,
    maybe_promote,
    write_set_learning,
)
from apps.catalog.collection_models import CollectionLearning, CollectionPack
from apps.catalog.models import CollectionItem
from apps.catalog.vault_uplift import (
    metals_market_open,
    run_hourly_spot_melt_if_open,
    select_vaults_for_nightly_uplift,
    uplift_workspace,
)
from apps.valuation.reports import build_vault_reports


def _auth(user_a):
    user, ws, token = user_a
    return user, ws, {
        "HTTP_AUTHORIZATION": f"Bearer {token}",
        "HTTP_X_WORKSPACE_ID": str(ws.id),
    }


@pytest.mark.django_db
def test_seed_core_packs_and_offline_slots():
    created = seed_core_collection_packs()
    assert created >= 1
    pack = CollectionPack.objects.get(set_key="lincoln-wheat-cents")
    # Full wheat checklist from fixtures — far beyond the old 5-slot sample
    assert pack.slots.count() >= 50
    assert pack.coverage_tier == CollectionPack.CoverageTier.CORE
    morgan = CollectionPack.objects.filter(set_key="morgan-dollars").first()
    assert morgan is not None
    assert morgan.slots.count() >= 90


@pytest.mark.django_db
def test_learning_rejects_dirty_payload():
    with pytest.raises(ValueError):
        assert_clean_payload({"slots": [], "workspace_id": "abc", "purchase_price": "1"})


@pytest.mark.django_db
def test_learning_cache_warm_and_promote():
    write_set_learning(
        "test-set",
        [{"slot_key": "a", "label": "A", "match_criteria": {"year": "1909"}}],
        confidence=0.9,
    )
    assert lookup_learning(set_key="test-set") is not None
    assert lookup_learning(set_key="test-set") is not None

    row = CollectionLearning.objects.get(set_key="test-set")
    row.confidence = PROMOTE_MIN_CONFIDENCE
    row.distinct_vault_hits = PROMOTE_MIN_VAULT_HITS
    row.save()
    from apps.catalog.stewardship_models import CorpusChangeProposal

    assert maybe_promote(row) is not None
    assert CorpusChangeProposal.objects.filter(
        proposal_kind=CorpusChangeProposal.Kind.LEARNED_CHECKLIST,
        source_ref="test-set",
        status=CorpusChangeProposal.Status.PENDING,
    ).exists()
    assert not CollectionPack.objects.filter(set_key="test-set").exists()

    low = write_set_learning(
        "low-conf",
        [{"slot_key": "x", "label": "X", "match_criteria": {}}],
        confidence=0.2,
    )
    low.distinct_vault_hits = 99
    low.save()
    assert maybe_promote(low) is None


@pytest.mark.django_db
def test_completeness_partial_lincoln(user_a):
    _user, workspace, _token = user_a
    seed_core_collection_packs()
    CollectionItem.objects.create(
        workspace=workspace,
        title="1909 Lincoln Wheat Cent",
        category=CollectionItem.Category.COIN,
        series="Lincoln Wheat",
        year="1909",
        mint_mark="",
        grade="BU",
    )
    CollectionItem.objects.create(
        workspace=workspace,
        title="1910-S Lincoln Wheat Cent",
        category=CollectionItem.Category.COIN,
        series="Lincoln Wheat",
        year="1910",
        mint_mark="S",
        grade="BU",
    )
    report = build_collection_completeness(workspace)
    lincoln = next(c for c in report["collections"] if c["set_key"] == "lincoln-wheat-cents")
    assert lincoln["owned"] >= 1
    assert lincoln["total"] > lincoln["owned"]
    assert lincoln["missing"]


@pytest.mark.django_db
def test_reports_gated_by_workspace_flag(user_a):
    _user, workspace, _token = user_a
    seed_core_collection_packs()
    workspace.collection_completeness_report_enabled = True
    workspace.save(update_fields=["collection_completeness_report_enabled"])
    assert "collection_completeness" in build_vault_reports(workspace)

    workspace.collection_completeness_report_enabled = False
    workspace.save(update_fields=["collection_completeness_report_enabled"])
    assert "collection_completeness" not in build_vault_reports(workspace)


@pytest.mark.django_db
def test_workspace_settings_completeness_owner_only(api_client, user_a, viewer_user):
    _user, _ws, headers = _auth(user_a)
    res = api_client.get("/api/v1/settings/workspace", **headers)
    assert res.status_code == 200
    assert res.json()["collection_completeness_report_enabled"] is True

    res = api_client.patch(
        "/api/v1/settings/workspace",
        data={"collection_completeness_report_enabled": False},
        content_type="application/json",
        **headers,
    )
    assert res.status_code == 200
    assert res.json()["collection_completeness_report_enabled"] is False

    _viewer, vws, vtoken = viewer_user
    vheaders = {
        "HTTP_AUTHORIZATION": f"Bearer {vtoken}",
        "HTTP_X_WORKSPACE_ID": str(vws.id),
    }
    res = api_client.patch(
        "/api/v1/settings/workspace",
        data={"collection_completeness_report_enabled": True},
        content_type="application/json",
        **vheaders,
    )
    assert res.status_code == 403


@pytest.mark.django_db
def test_uplift_market_window_and_flags(user_a):
    _user, workspace, _token = user_a
    closed = datetime(2026, 12, 15, 3, 0, tzinfo=UTC)
    open_t = datetime(2026, 12, 15, 15, 0, tzinfo=UTC)
    assert metals_market_open(closed) is False
    assert metals_market_open(open_t) is True
    select_vaults_for_nightly_uplift(now=closed)

    CollectionItem.objects.create(
        workspace=workspace,
        title="Loose Morgan",
        category=CollectionItem.Category.COIN,
        series="Morgan",
        year="1921",
    )
    with mock.patch("apps.catalog.vault_uplift.lookup_identity_from_learnings", return_value=None):
        with mock.patch("apps.valuation.services.refresh_item_melt_from_latest_spot"):
            result = uplift_workspace(workspace)
    assert "flags" in result
    assert any(f["flag"] == "missing_purchase_price" for f in result["flags"])
    workspace.refresh_from_db()
    assert workspace.last_uplifted_at is not None

    with mock.patch("apps.catalog.vault_uplift.metals_market_open", return_value=False):
        assert run_hourly_spot_melt_if_open()["skipped"] is True
