"""Physical verification logs and PHYSICALLY VERIFIED badge."""

from __future__ import annotations

from decimal import Decimal

import pytest

from apps.accounts.models import AccountSubscription, PlanTier
from apps.catalog.models import CollectionItem
from apps.verification.models import PhysicalVerificationLog

BASE = "/api/v1/catalog"


def _h(token, ws=None):
    h = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        h["HTTP_X_WORKSPACE_ID"] = str(ws)
    return h


def _tier(user, tier):
    AccountSubscription.objects.update_or_create(
        user=user,
        defaults={
            "tier": tier,
            "source": AccountSubscription.Source.ADMIN_OVERRIDE,
            "status": AccountSubscription.Status.ACTIVE,
        },
    )


@pytest.fixture
def plus(user_a):
    user, ws, token = user_a
    _tier(user, PlanTier.PLUS)
    return user, ws, token


def test_create_and_list_verifications_badge(api_client, plus):
    _, ws, token = plus
    item = CollectionItem.objects.create(
        workspace=ws,
        title="Krugerrand",
        category=CollectionItem.Category.COIN,
        market_value_unit=Decimal("2500"),
        quantity=1,
    )
    detail = api_client.get(f"{BASE}/items/{item.id}", **_h(token, ws.id))
    assert detail.status_code == 200
    assert detail.json()["physically_verified"] is False

    r = api_client.post(
        f"{BASE}/items/{item.id}/verifications",
        data={
            "method": "ACOUSTIC_PING",
            "passed": True,
            "resonance_hz": "4550.0",
            "notes": "Unsourced ping stored unscored",
        },
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert r.status_code == 200
    assert r.json()["method"] == "ACOUSTIC_PING"
    assert r.json()["overall_status"] == "INCONCLUSIVE"
    assert r.json()["passed"] is False

    listed = api_client.get(f"{BASE}/items/{item.id}/verifications", **_h(token, ws.id))
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    # Unscored ping does not mark item verified
    detail_unverified = api_client.get(f"{BASE}/items/{item.id}", **_h(token, ws.id))
    assert detail_unverified.json()["physically_verified"] is False

    # Passing measured weight check marks item verified
    r_wt = api_client.post(
        f"{BASE}/items/{item.id}/verifications",
        data={
            "method": "SPECIFIC_GRAVITY",
            "passed": True,
            "measured_weight_g": "33.93",
            "notes": "Measured Krugerrand weight within tolerance",
        },
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert r_wt.status_code == 200
    assert r_wt.json()["overall_status"] == "PASSED"

    detail2 = api_client.get(f"{BASE}/items/{item.id}", **_h(token, ws.id))
    assert detail2.json()["physically_verified"] is True


def test_free_tier_can_log_counterfeit_safety_checks(api_client, user_b):
    user, ws, token = user_b
    _tier(user, PlanTier.FREE)
    item = CollectionItem.objects.create(
        workspace=ws,
        title="ASE",
        category=CollectionItem.Category.COIN,
        quantity=1,
    )
    # Empty MANUAL submission is INCONCLUSIVE regardless of client passed flag
    r_empty = api_client.post(
        f"{BASE}/items/{item.id}/verifications",
        data={"method": "MANUAL", "passed": True},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert r_empty.status_code == 200
    assert r_empty.json()["overall_status"] == "INCONCLUSIVE"
    assert r_empty.json()["passed"] is False

    # Manual Sigma instrument attestation keeps existing passing behavior
    r_sigma = api_client.post(
        f"{BASE}/items/{item.id}/verifications",
        data={"method": "SIGMA", "passed": True, "sigma_reading": "PASS .999 Ag"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert r_sigma.status_code == 200
    assert r_sigma.json()["passed"] is True


def test_failed_log_does_not_set_badge(api_client, plus):
    _, ws, token = plus
    item = CollectionItem.objects.create(
        workspace=ws,
        title="Fake",
        category=CollectionItem.Category.COIN,
        quantity=1,
    )
    api_client.post(
        f"{BASE}/items/{item.id}/verifications",
        data={"method": "SPECIFIC_GRAVITY", "passed": False, "measured_sg": "8.9"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    detail = api_client.get(f"{BASE}/items/{item.id}", **_h(token, ws.id))
    assert detail.json()["physically_verified"] is False
    assert PhysicalVerificationLog.objects.filter(item=item).count() == 1
