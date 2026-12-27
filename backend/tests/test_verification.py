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
            "notes": "Matches Krugerrand canonical profile",
        },
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert r.status_code == 200
    assert r.json()["method"] == "ACOUSTIC_PING"

    listed = api_client.get(f"{BASE}/items/{item.id}/verifications", **_h(token, ws.id))
    assert listed.status_code == 200
    assert len(listed.json()) == 1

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
    r = api_client.post(
        f"{BASE}/items/{item.id}/verifications",
        data={"method": "MANUAL", "passed": True},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert r.status_code == 200
    assert r.json()["passed"] is True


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
