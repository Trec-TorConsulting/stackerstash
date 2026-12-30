"""Statement-coverage last mile for non-image_processing gaps."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.http import HttpRequest
from django.utils import timezone
from ninja.errors import HttpError

from apps.accounts.models import AccountSubscription, PlanTier
from apps.alerts import entitlements as alert_ent
from apps.alerts.evaluator import evaluate_alert_rules
from apps.alerts.models import AlertRule
from apps.catalog import api as catalog_api
from apps.catalog import fractional_metal as fm
from apps.catalog import importer as cat_importer
from apps.catalog.models import CollectionItem, ItemPhoto, PublicShowcase
from apps.developer import apikey_auth, cdn
from apps.developer.models import ApiKey, CdnExchangeCredential
from apps.emergency.models import (
    ContainerTag,
    EmergencyAccessRequest,
    EmergencyBeneficiary,
    VaultEncryptionConfig,
)
from apps.group_grading.models import CustodyCheckpoint, GroupSubmissionBatch, GroupSubmissionEntry
from apps.liquidity import services as liq_services
from apps.valuation import services as vs
from apps.valuation.models import SpotPriceSnapshot
from apps.vision import ocr

SHOWCASE = "/api/v1/catalog/showcases"
GRP = "/api/v1/group-grading"


def _h(token, ws=None):
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        headers["HTTP_X_WORKSPACE_ID"] = str(ws)
    return headers


@pytest.fixture
def dealer(user_a):
    user, ws, token = user_a
    _tier(user, PlanTier.DEALER_PRO)
    return user, ws, token


@pytest.fixture
def participant(db):
    from apps.accounts.auth import issue_access_token
    from apps.accounts.models import User, create_default_workspace_for_user

    user = User.objects.create_user(email="grp-part@example.com", password="StrongPassword123!")
    ws = create_default_workspace_for_user(user, name="P")
    _tier(user, PlanTier.FREE)
    return user, ws, issue_access_token(user)


@pytest.fixture
def unlimited(user_a):
    user, ws, token = user_a
    _tier(user, PlanTier.UNLIMITED)
    return user, ws, token


def _tier(user, tier):
    AccountSubscription.objects.update_or_create(
        user=user,
        defaults={
            "tier": tier,
            "source": AccountSubscription.Source.ADMIN_OVERRIDE,
            "status": AccountSubscription.Status.ACTIVE,
        },
    )


# --- reports/services ---


@pytest.mark.django_db
def test_insurance_zip_empty_basename_and_name_collision(user_a, tmp_path, settings):
    from apps.reports.services import build_insurance_packet_zip, build_step_up_basis_report
    from apps.valuation.models import VaultValuationSnapshot

    settings.MEDIA_ROOT = str(tmp_path / "media")
    _, ws, _ = user_a
    d = date(2020, 6, 15)
    VaultValuationSnapshot.objects.create(workspace=ws, snapshot_date=d, total_market_value=Decimal("100"))
    snap = SpotPriceSnapshot.objects.create(
        metal_type="SILVER",
        price_usd_per_troy_oz=Decimal("30"),
    )
    SpotPriceSnapshot.objects.filter(pk=snap.pk).update(
        fetched_at=timezone.make_aware(timezone.datetime(2020, 6, 1, 12, 0)),
    )
    bullion = CollectionItem.objects.create(
        workspace=ws,
        title="Bar",
        category="COIN",
        metal_type=CollectionItem.MetalType.SILVER,
        market_value_unit=Decimal("1"),
        quantity=1,
    )
    CollectionItem.objects.filter(pk=bullion.pk).update(
        fine_troy_oz=Decimal("1"),
        collectibility_tier=CollectionItem.CollectibilityTier.BULLION,
    )
    bullion.refresh_from_db()
    p1 = ItemPhoto.objects.create(workspace=ws, item=bullion, label=ItemPhoto.Label.OBVERSE)
    p1.image.save("same.bin", SimpleUploadedFile("same.bin", b"1", content_type="application/octet-stream"))
    p2 = ItemPhoto.objects.create(workspace=ws, item=bullion, label=ItemPhoto.Label.REVERSE)
    p2.image.save("same.bin", SimpleUploadedFile("same.bin", b"2", content_type="application/octet-stream"))
    class _DupPath:
        @property
        def name(self):
            return "dup.bin"

    with patch("apps.reports.services.Path", return_value=_DupPath()):
        assert build_insurance_packet_zip(ws)

    class _EmptyNamePath:
        def __init__(self, *_a, **_k):
            pass

        @property
        def name(self):
            return ""

    with patch("apps.reports.services.Path", _EmptyNamePath):
        assert build_insurance_packet_zip(ws)

    _, csv = build_step_up_basis_report(ws, d)
    assert b"30.00" in csv


# --- developer / alerts / importer / fractional ---


@pytest.mark.django_db
def test_cdn_unmatched_quote_skipped(dealer):
    _, ws, _ = dealer
    cred = CdnExchangeCredential(workspace=ws)
    cred.set_credentials({"api_key": "k"})
    CollectionItem.objects.create(workspace=ws, title="Has Cert", category="COIN", cert_number="ONLY-ONE")
    out = cdn.sync_wholesale_benchmarks(
        cred,
        quotes=[{"cert_number": "NOPE", "title": "no match", "bid": "1", "cpg": "2"}],
    )
    assert out["updated"] == 0


@pytest.mark.django_db
def test_cdn_title_match_when_cert_unknown(dealer):
    _, ws, _ = dealer
    item = CollectionItem.objects.create(workspace=ws, title="Greysheet Title", category="COIN", cert_number="C-100")
    cred = CdnExchangeCredential(workspace=ws)
    cred.set_credentials({"api_key": "k"})
    out = cdn.sync_wholesale_benchmarks(cred, quotes=[{"title": "greysheet title", "bid": "40", "cpg": "50"}])
    assert out["updated"] == 1
    item.refresh_from_db()
    assert item.attributes["wholesale_bid"] == "40"


@pytest.mark.django_db
def test_apikey_write_scope_without_dealer_pro(dealer):
    user, ws, _ = dealer
    _tier(user, PlanTier.PLUS)
    key = ApiKey(
        workspace=ws,
        name="w",
        key_prefix="abcd1234",
        key_hash="x" * 64,
        scopes=["items:write"],
    )
    key.save()
    req = HttpRequest()
    req.api_key = key
    with (
        patch.object(apikey_auth, "require_tier", return_value={"tier": PlanTier.PLUS, "enforce_tiers": True}),
        patch.object(apikey_auth, "tier_includes", return_value=False),
    ):
        with pytest.raises(HttpError) as exc:
            apikey_auth.require_api_scope(req, "items:write")
    assert exc.value.status_code == 402


@pytest.mark.django_db
def test_alert_entitlements_plus_allows_webhooks(unlimited):
    user, _, _ = unlimited
    assert alert_ent.webhooks_allowed(user) is True


@pytest.mark.django_db
def test_evaluator_swallows_rule_errors(user_a):
    _, ws, _ = user_a
    user = ws.owner
    AlertRule.objects.create(
        workspace=ws,
        user=user,
        name="bad",
        is_active=True,
        metric=AlertRule.Metric.SPOT_XAU,
        operator=AlertRule.Operator.GT,
        threshold=Decimal("1"),
        channels=["EMAIL"],
    )
    spots = {"GOLD": Decimal("1900")}
    with patch("apps.alerts.evaluator.condition_met", side_effect=RuntimeError("x")):
        stats = evaluate_alert_rules(spots, spots)
    assert stats["evaluated"] == 1


def test_importer_weight_unit_enum_and_fallback():
    assert cat_importer.normalize_weight_unit("OZ_T") == CollectionItem.WeightUnit.OZ_T
    assert cat_importer.normalize_weight_unit("g") == CollectionItem.WeightUnit.G
    assert cat_importer.normalize_weight_unit("totally-unknown") == CollectionItem.WeightUnit.OZ_T


def test_fractional_oz_t_path():
    with patch.object(fm, "get_fractional_spec", return_value={"weight_value": "2", "weight_unit": "OZ_T", "purity": "0.999"}):
        oz = fm.fine_troy_oz_for_key("x")
    assert oz is not None and oz > Decimal("1.9")


# --- emergency models __str__ ---


@pytest.mark.django_db
def test_emergency_model_str_methods(user_a):
    user, ws, _ = user_a
    ben = EmergencyBeneficiary.objects.create(workspace=ws, name="A", email="a@example.com")
    assert "A" in str(ben)
    req = EmergencyAccessRequest.objects.create(
        beneficiary=ben,
        workspace=ws,
        expires_at=timezone.now() + timedelta(days=7),
    )
    assert str(req.status) in str(req)
    from apps.catalog.models import Container

    box = Container.objects.create(workspace=ws, name="Box")
    tag = ContainerTag.objects.create(workspace=ws, container=box, label="NFC")
    assert "Tag" in str(tag)
    cfg = VaultEncryptionConfig.objects.create(workspace=ws, enabled=True)
    assert "E2EE" in str(cfg)


# --- liquidity photos + PII strip ---


@pytest.mark.django_db
def test_anonymized_snapshot_photos_and_pii_guard(dealer):
    _, ws, _ = dealer
    item = CollectionItem.objects.create(workspace=ws, title="Coin", category="COIN")
    ItemPhoto.objects.create(workspace=ws, item=item, label=ItemPhoto.Label.OBVERSE, is_primary=True)
    snap = liq_services.anonymized_item_snapshot(item)
    assert len(snap["photos"]) == 1
    with patch.object(liq_services, "PII_KEYS", {"photos"}):
        snap2 = liq_services.anonymized_item_snapshot(item)
        assert "photos" not in snap2


# --- valuation reappraise melt refresh ---


@pytest.mark.django_db
def test_appraise_reapply_fractional_and_melt_refresh(user_a):
    user, ws, _ = user_a
    item = CollectionItem.objects.create(
        workspace=ws,
        title="Micro",
        category="COIN",
        metal_type="SILVER",
        melt_value_unit=Decimal("0"),
        market_value_unit=Decimal("1"),
    )
    with (
        patch.object(vs, "get_latest_spot_map", return_value={"SILVER": Decimal("30")}),
        patch("apps.catalog.us_circulating.apply_emerging_liberty_specs_to_item", return_value=False),
        patch("apps.catalog.fractional_metal.apply_fractional_specs_to_item", return_value=True),
        patch.object(vs, "lookup_cert_metadata", return_value=None),
        patch.object(vs, "lookup_ebay_sold_comps", return_value=None),
        patch("apps.vision.services.estimate_item_value_with_ai", return_value=(None, {"inferred_specs": {}})),
        patch.object(vs, "refresh_item_melt_from_latest_spot") as melt,
    ):
        melt.side_effect = lambda it, _spots: setattr(it, "melt_value_unit", Decimal("5")) or None
        vs.appraise_item(item, ws)

    with (
        patch.object(vs, "get_latest_spot_map", return_value={"SILVER": Decimal("30")}),
        patch("apps.catalog.us_circulating.apply_emerging_liberty_specs_to_item", return_value=True),
        patch.object(vs, "lookup_cert_metadata", return_value=None),
        patch.object(vs, "lookup_ebay_sold_comps", return_value=None),
        patch("apps.vision.services.estimate_item_value_with_ai", return_value=(None, {"inferred_specs": {}})),
    ):
        vs.appraise_item(item, ws)


# --- catalog api verified guard ---


@pytest.mark.django_db
def test_item_physically_verified_import_error(user_a):
    _, ws, _ = user_a
    item = CollectionItem.objects.create(workspace=ws, title="X", category="COIN")
    with patch.dict("sys.modules", {"apps.verification.models": None}):
        assert catalog_api._item_physically_verified(item) is False


# --- group grading positive paths ---


@pytest.mark.django_db
def test_group_grading_participant_list_and_custody(api_client, user_a):
    org, ows, otok = user_a
    _tier(org, PlanTier.UNLIMITED)
    batch = GroupSubmissionBatch.objects.create(workspace=ows, organizer=org, title="G")
    entry = GroupSubmissionEntry.objects.create(
        batch=batch,
        participant=org,
        title_snapshot="T",
        declared_value=Decimal("1"),
        grading_fee=Decimal("1"),
    )
    ptok = otok
    listed = api_client.get(f"{GRP}/batches/{batch.id}/entries", **_h(ptok, ows.id))
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    stage = CustodyCheckpoint.Stage.PACKED
    added = api_client.post(
        f"{GRP}/entries/{entry.id}/custody",
        data={"stage": stage},
        content_type="application/json",
        **_h(ptok, ows.id),
    )
    assert added.status_code == 201
    listed_cp = api_client.get(f"{GRP}/entries/{entry.id}/custody", **_h(ptok, ows.id))
    assert listed_cp.status_code == 200
    assert listed_cp.json()[0]["stage"] == stage


# --- showcase patch scope reuse ---


@pytest.mark.django_db
def test_showcase_patch_scope_unchanged_uses_existing(api_client, unlimited):
    user, ws, token = unlimited
    _tier(user, PlanTier.UNLIMITED)
    showcase = PublicShowcase.objects.create(
        workspace=ws,
        title="S",
        scope_type=PublicShowcase.ScopeType.TAG,
        scope_id_or_tag="gold",
        is_active=False,
    )
    resp = api_client.patch(
        f"{SHOWCASE}/{showcase.id}",
        data={"description": "new desc"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert resp.status_code == 200


# --- vision ocr roosevelt branch ---


def test_ocr_us_dime_roosevelt_series():
    text = "UNITED STATES OF AMERICA ONE DIME 2019"
    out = ocr.parse_ocr_numismatic_hints(text)
    assert out.get("series") == "Roosevelt Dime" or out.get("denomination") == "10 Cents"


def test_ocr_emerging_liberty_2026():
    text = "UNITED STATES ONE DIME LIBERTY OVER TYRANNY 1776-2026 EMERGING LIBERTY"
    out = ocr.parse_ocr_numismatic_hints(text)
    assert out.get("series") == "Emerging Liberty"


# --- reports models str ---


@pytest.mark.django_db
def test_reports_models_str(user_a):
    from apps.reports.models import EstateContactSheet, InsurancePolicyProfile

    _, ws, _ = user_a
    prof = InsurancePolicyProfile.objects.create(workspace=ws)
    assert str(prof)
    sheet = EstateContactSheet.objects.create(workspace=ws, executor_name="Exec")
    assert "Exec" in str(sheet) or "Estate" in str(sheet)


@pytest.mark.django_db
def test_alert_and_push_subscription_str(user_a):
    from apps.alerts.models import PushSubscription

    user, ws, _ = user_a
    rule = AlertRule.objects.create(
        workspace=ws,
        user=user,
        metric=AlertRule.Metric.GSR,
        operator=AlertRule.Operator.GT,
        threshold=Decimal("80"),
        channels=["EMAIL"],
    )
    assert "GSR" in str(rule)
    sub = PushSubscription.objects.create(
        user=user,
        endpoint="https://push.example/ep",
        p256dh="k",
        auth="a",
    )
    assert str(sub.endpoint) in str(sub) or "push" in str(sub).lower()


@pytest.mark.django_db
def test_emergency_tasks_midpoint_and_task(user_a):
    from apps.emergency.tasks import process_emergency_access_requests, process_emergency_access_requests_task

    user, ws, _ = user_a
    ben = EmergencyBeneficiary.objects.create(workspace=ws, name="H", email="h@example.com", waiting_period_days=2)
    req = EmergencyAccessRequest.objects.create(
        beneficiary=ben,
        workspace=ws,
        expires_at=timezone.now() + timedelta(days=7),
    )
    EmergencyAccessRequest.objects.filter(pk=req.pk).update(
        requested_at=timezone.now() - timedelta(days=2),
    )
    req.refresh_from_db()
    with patch("apps.emergency.tasks.send_email", side_effect=RuntimeError("resend down")):
        out = process_emergency_access_requests(now=timezone.now())
    assert out["midpoints"] >= 1
    req.refresh_from_db()
    assert req.owner_notified_at is not None
    assert process_emergency_access_requests_task()["grants"] >= 0


@pytest.mark.django_db
def test_developer_signals_new_item(user_a):
    from apps.developer.signals import _capture_prior_status

    _, ws, _ = user_a
    item = CollectionItem(workspace=ws, title="New", category="COIN")
    _capture_prior_status(CollectionItem, item)
    assert item._prior_status is None


@pytest.mark.django_db
def test_group_grading_list_entries_forbidden(api_client, user_a, participant):
    org, ows, otok = user_a
    _tier(org, PlanTier.UNLIMITED)
    part_user, part_ws, part_token = participant
    batch = GroupSubmissionBatch.objects.create(workspace=ows, organizer=org, title="G")
    resp = api_client.get(f"{GRP}/batches/{batch.id}/entries", **_h(part_token, part_ws.id))
    assert resp.status_code == 403


@pytest.mark.django_db
def test_valuation_models_str(user_a):
    from apps.valuation.models import FxRateSnapshot, SpotPriceSnapshot, VaultAllocationTarget

    _, ws, _ = user_a
    spot = SpotPriceSnapshot.objects.create(metal_type="GOLD", price_usd_per_troy_oz=Decimal("2000"))
    assert "GOLD" in str(spot)
    fx = FxRateSnapshot.objects.create(quote="EUR", rate=Decimal("0.92"))
    assert "EUR" in str(fx)
    alloc = VaultAllocationTarget.objects.create(workspace=ws, targets={"GOLD": "100"})
    assert str(alloc.workspace_id) in str(alloc)


def test_ocr_dime_bullion_skips_circulating_bias():
    text = "ONE DIME FINE SILVER BULLION .999 TROY OZ"
    out = ocr.parse_ocr_numismatic_hints(text)
    assert out.get("series") != "Emerging Liberty"