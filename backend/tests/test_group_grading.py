"""Group grading privacy, largest-remainder allocation, return roll-up."""

from __future__ import annotations

from decimal import Decimal

import pytest

from apps.accounts.auth import issue_access_token
from apps.accounts.models import AccountSubscription, PlanTier, User, create_default_workspace_for_user
from apps.catalog.models import CollectionItem
from apps.group_grading.allocator import allocate_shared_fees, apply_allocations
from apps.group_grading.models import GroupSubmissionBatch, GroupSubmissionEntry

BASE = "/api/v1/group-grading"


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
def organizer(user_a):
    user, ws, token = user_a
    _tier(user, PlanTier.UNLIMITED)
    return user, ws, token


@pytest.fixture
def participant(db):
    user = User.objects.create_user(email="clubber@example.com", password="StrongPassword123!")
    ws = create_default_workspace_for_user(user, name="Clubber")
    _tier(user, PlanTier.FREE)
    return user, ws, issue_access_token(user)


def test_proportional_rounding_and_privacy(api_client, organizer, participant):
    org_user, org_ws, org_token = organizer
    part_user, part_ws, part_token = participant
    created = api_client.post(
        f"{BASE}/batches",
        data={
            "title": "Club March",
            "shared_shipping_fee": "10.00",
            "shared_insurance_fee": "0",
            "split_mode": "PROPORTIONAL_VALUE",
        },
        content_type="application/json",
        **_h(org_token, org_ws.id),
    )
    assert created.status_code == 201, created.content
    token = created.json()["invite_token"]
    batch_id = created.json()["id"]

    # Organizer adds their item
    org_item = CollectionItem.objects.create(workspace=org_ws, title="Org coin", category="COIN", market_value_unit=Decimal("100"))
    api_client.post(
        f"{BASE}/join/{token}",
        data={"item_id": str(org_item.id), "declared_value": "100", "grading_fee": "30"},
        content_type="application/json",
        **_h(org_token, org_ws.id),
    )
    # Participant joins with their own vault item — organizer must not see participant vault
    part_item = CollectionItem.objects.create(workspace=part_ws, title="Secret vault coin", category="COIN", market_value_unit=Decimal("50"), purchase_price=Decimal("40"))
    join = api_client.post(
        f"{BASE}/join/{token}",
        data={"item_id": str(part_item.id), "declared_value": "50", "grading_fee": "30"},
        content_type="application/json",
        **_h(part_token, part_ws.id),
    )
    assert join.status_code == 201, join.content

    batch = GroupSubmissionBatch.objects.get(id=batch_id)
    shares = allocate_shared_fees(batch)
    assert sum(shares, Decimal("0")) == Decimal("10.00")
    # 100:50 → 6.67 + 3.33
    assert sorted(shares) == [Decimal("3.33"), Decimal("6.67")]

    # Participant only sees own entries
    mine = api_client.get(f"{BASE}/batches/{batch_id}/entries", **_h(part_token, part_ws.id))
    assert mine.status_code == 200 and len(mine.json()) == 1
    assert mine.json()[0]["title_snapshot"] == "Secret vault coin"

    # Organizer sees both snapshots but cannot list participant vault items via this API
    all_entries = api_client.get(f"{BASE}/batches/{batch_id}/entries", **_h(org_token, org_ws.id))
    assert len(all_entries.json()) == 2
    vault_leak = api_client.get("/api/v1/catalog/items", **_h(org_token, part_ws.id))
    assert vault_leak.status_code in (403, 404) or (
        vault_leak.status_code == 200 and all(i.get("title") != "Secret vault coin" for i in (vault_leak.json() if isinstance(vault_leak.json(), list) else vault_leak.json().get("results", [])))
    )

    apply_allocations(batch)
    entry = GroupSubmissionEntry.objects.get(participant=part_user)
    api_client.post(
        f"{BASE}/batches/{batch_id}/status",
        data={"status": "SHIPPED"},
        content_type="application/json",
        **_h(org_token, org_ws.id),
    )
    custody = api_client.post(
        f"{BASE}/entries/{entry.id}/custody",
        data={"stage": "RECEIVED", "notes": "Photo on file"},
        content_type="application/json",
        **_h(org_token, org_ws.id),
    )
    assert custody.status_code == 201

    ret = api_client.post(
        f"{BASE}/entries/{entry.id}/return",
        data={"result_grade": "MS65", "result_cert_number": "999"},
        content_type="application/json",
        **_h(org_token, org_ws.id),
    )
    assert ret.status_code == 200
    part_item.refresh_from_db()
    # 40 + grading 30 + allocated ~3.33
    assert part_item.cert_number == "999"
    assert part_item.purchase_price == Decimal("73.33")
