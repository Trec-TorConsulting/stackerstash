"""Target remaining single-digit statement gaps outside image_processing."""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.utils import timezone

from apps.accounts.models import AccountSubscription, PlanTier
from apps.catalog import importer as cat_importer
from apps.catalog.models import CollectionItem, PublicShowcase
from apps.developer import api as dev_api
from apps.developer import signals as dev_signals
from apps.developer import webhooks
from apps.developer.models import ApiKey
from apps.syndication import listing as syn_listing
from apps.syndication.models import ListingExportJob
from apps.valuation import valuation_math as vm
from apps.valuation.models import VaultValuationSnapshot
from apps.valuation.tasks import snapshot_vault_valuations_task
from apps.verification.models import PhysicalVerificationLog


@pytest.fixture
def dealer(user_a):
    user, ws, token = user_a
    AccountSubscription.objects.update_or_create(
        user=user,
        defaults={
            "tier": PlanTier.DEALER_PRO,
            "source": AccountSubscription.Source.ADMIN_OVERRIDE,
            "status": AccountSubscription.Status.ACTIVE,
        },
    )
    return user, ws, token


@pytest.mark.django_db
def test_public_showcase_str(user_a):
    _, ws, _ = user_a
    sc = PublicShowcase.objects.create(workspace=ws, title="Vault", slug="vault-1")
    assert "Vault" in str(sc)


@pytest.mark.django_db
def test_physical_verification_log_str(user_a):
    _, ws, _ = user_a
    item = CollectionItem.objects.create(workspace=ws, title="C", category="COIN")
    log = PhysicalVerificationLog.objects.create(workspace=ws, item=item, method="MANUAL", passed=True)
    assert "pass" in str(log)


def test_convert_usd_and_importer_weight_enum():
    assert vm.convert_usd(Decimal("10"), Decimal("0.9")) == Decimal("9.00")
    assert cat_importer.normalize_weight_unit("g") == CollectionItem.WeightUnit.G


@pytest.mark.django_db
def test_snapshot_vault_task_locked(user_a):
    cache.add("lock:valuation:snapshot_vaults", True, timeout=600)
    try:
        out = snapshot_vault_valuations_task()
        assert out.get("skipped") == "locked"
    finally:
        cache.delete("lock:valuation:snapshot_vaults")


@pytest.mark.django_db
def test_vault_snapshot_str(user_a):
    _, ws, _ = user_a
    snap = VaultValuationSnapshot.objects.create(
        workspace=ws, snapshot_date=timezone.now().date(), total_market_value=Decimal("9")
    )
    assert str(snap.workspace_id) in str(snap)


def test_listing_fmt_decimal():
    assert syn_listing._fmt_decimal(None) == ""
    assert syn_listing._fmt_decimal(Decimal("1.5000"), places=2) == "1.5"


@pytest.mark.django_db
def test_listing_export_job_artifact_url_empty(dealer):
    _, ws, _ = dealer
    job = ListingExportJob.objects.create(
        workspace=ws,
        channel="HIBID",
        status=ListingExportJob.Status.COMPLETED,
        artifact_path="",
    )
    assert job.artifact_url == ""


@pytest.mark.django_db
def test_developer_api_key_out_without_secret(dealer):
    _, ws, _ = dealer
    key = ApiKey.objects.create(
        workspace=ws,
        name="k",
        key_prefix="abcd1234",
        key_hash="a" * 64,
        scopes=[],
    )
    out = dev_api._key_out(key)
    assert out.key_prefix == "abcd1234"


@pytest.mark.django_db
def test_developer_capture_prior_status_new_item(user_a):
    _, ws, _ = user_a
    item = CollectionItem(workspace=ws, title="N", category="COIN")
    dev_signals._capture_prior_status(CollectionItem, item)
    assert item._prior_status is None


def test_webhook_url_validates_host():
    with patch("apps.developer.webhooks.validate_and_resolve_host") as v:
        webhooks.validate_webhook_url("https://example.com/hook")
        v.assert_called_once()