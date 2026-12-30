"""Fancy serial classifier, grading fee roll-up, NFC cert resolve."""

from __future__ import annotations

from decimal import Decimal

import pytest

from apps.accounts.models import AccountSubscription, PlanTier
from apps.catalog.models import CollectionItem
from apps.grading.banknote import classify_banknote_serial
from apps.grading.models import GradingSubmissionBatch, GradingSubmissionLine
from apps.grading.services import complete_returned_line

BASE = "/api/v1/grading"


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
def unlimited(user_a):
    user, ws, token = user_a
    _tier(user, PlanTier.UNLIMITED)
    return user, ws, token


@pytest.mark.parametrize(
    "serial,expected",
    [
        ("A12345678★", ["STAR_NOTE"]),
        ("12344321", ["RADAR"]),
        ("12341234", ["REPEATER"]),
        ("77777777", ["SOLID"]),
        ("01010101", ["BINARY"]),
        ("12345678", ["LADDER"]),
        ("0000123", ["LOW_SERIAL"]),
    ],
)
def test_classify_banknote_serial(serial, expected):
    tags = classify_banknote_serial(serial)
    for tag in expected:
        assert tag in tags


def test_fee_rollup_proportional(unlimited):
    _, ws, _ = unlimited
    a = CollectionItem.objects.create(workspace=ws, title="Coin A", category="COIN", purchase_price=Decimal("100"))
    b = CollectionItem.objects.create(workspace=ws, title="Coin B", category="COIN", purchase_price=Decimal("50"))
    batch = GradingSubmissionBatch.objects.create(
        workspace=ws,
        service="PCGS",
        shipping_fee=Decimal("30"),
        insurance_fee=Decimal("20"),
        handling_fee=Decimal("10"),
    )
    la = GradingSubmissionLine.objects.create(
        batch=batch, item=a, declared_value=Decimal("1000"), grading_fee=Decimal("40")
    )
    lb = GradingSubmissionLine.objects.create(
        batch=batch, item=b, declared_value=Decimal("500"), grading_fee=Decimal("40")
    )
    # total batch fees 60; A gets 2/3=40, B gets 1/3=20
    complete_returned_line(la, returned_grade="MS65", returned_cert_number="111")
    complete_returned_line(lb, returned_grade="MS64", returned_cert_number="222")
    a.refresh_from_db()
    b.refresh_from_db()
    assert a.purchase_price == Decimal("180.00")  # 100 + 40 grade + 40 alloc
    assert b.purchase_price == Decimal("110.00")  # 50 + 40 grade + 20 alloc
    assert a.category == "SLAB" and a.cert_number == "111"


def test_batches_api_and_nfc(api_client, unlimited):
    _, ws, token = unlimited
    item = CollectionItem.objects.create(workspace=ws, title="Raw Morgan", category="COIN", cert_number="")
    created = api_client.post(
        f"{BASE}/batches",
        data={
            "service": "PCGS",
            "submission_number": "S-1",
            "shipping_fee": "10",
            "insurance_fee": "0",
            "handling_fee": "0",
            "lines": [{"item_id": str(item.id), "declared_value": "200", "grading_fee": "35"}],
        },
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert created.status_code == 201, created.content
    batch_id = created.json()["id"]
    line_id = created.json()["lines"][0]["id"]
    pack = api_client.get(f"{BASE}/batches/{batch_id}/packing-list", **_h(token, ws.id))
    assert pack.status_code == 200 and b"Raw Morgan" in pack.content

    ret = api_client.post(
        f"{BASE}/batches/{batch_id}/lines/{line_id}/return",
        data={"returned_grade": "MS65", "returned_cert_number": "87654321"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert ret.status_code == 200 and ret.json()["status"] == "RETURNED"
    item.refresh_from_db()
    assert item.cert_number == "87654321" and item.purchase_price == Decimal("45.00")

    nfc = api_client.post(
        f"{BASE}/nfc/resolve",
        data={"uri": "https://www.pcgs.com/cert/87654321"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert nfc.status_code == 200 and nfc.json()["matches"][0]["cert_number"] == "87654321"


def test_batch_lifecycle_edit_cancel_reopen_lines_and_delete(api_client, unlimited):
    _, ws, token = unlimited
    headers = _h(token, ws.id)
    a = CollectionItem.objects.create(workspace=ws, title="Coin A", category="COIN", purchase_price=Decimal("100"))
    b = CollectionItem.objects.create(workspace=ws, title="Coin B", category="COIN", purchase_price=Decimal("50"))

    # Duplicate item on create rejected
    dup = api_client.post(
        f"{BASE}/batches",
        data={
            "service": "PMG",
            "lines": [
                {"item_id": str(a.id), "declared_value": "100", "grading_fee": "20"},
                {"item_id": str(a.id), "declared_value": "100", "grading_fee": "20"},
            ],
        },
        content_type="application/json",
        **headers,
    )
    assert dup.status_code == 400

    # Create with expanded service enum (PSA)
    created = api_client.post(
        f"{BASE}/batches",
        data={
            "service": "PSA",
            "submission_number": "PSA-1",
            "tier_name": "Value",
            "shipping_fee": "30",
            "insurance_fee": "0",
            "handling_fee": "0",
            "notes": "Initial note",
            "lines": [{"item_id": str(a.id), "declared_value": "200", "grading_fee": "25"}],
        },
        content_type="application/json",
        **headers,
    )
    assert created.status_code == 201
    batch_id = created.json()["id"]
    assert Decimal(created.json()["lines"][0]["allocated_batch_fee"]) == Decimal("30.00")

    # Add line b -> fee reallocates equally (200 each -> 15 each)
    added = api_client.post(
        f"{BASE}/batches/{batch_id}/lines",
        data={"item_id": str(b.id), "declared_value": "200", "grading_fee": "25"},
        content_type="application/json",
        **headers,
    )
    assert added.status_code == 201
    assert len(added.json()["lines"]) == 2
    assert Decimal(added.json()["lines"][0]["allocated_batch_fee"]) == Decimal("15.00")
    line_a_id = next(line["id"] for line in added.json()["lines"] if line["item_id"] == str(a.id))
    line_b_id = next(line["id"] for line in added.json()["lines"] if line["item_id"] == str(b.id))

    # Duplicate add rejected
    dup_add = api_client.post(
        f"{BASE}/batches/{batch_id}/lines",
        data={"item_id": str(b.id), "declared_value": "200", "grading_fee": "25"},
        content_type="application/json",
        **headers,
    )
    assert dup_add.status_code == 400

    # Patch batch updates metadata and reallocates fees
    patched = api_client.patch(
        f"{BASE}/batches/{batch_id}",
        data={
            "service": "PCGS",
            "submission_number": "PCGS-99",
            "tier_name": "Economy",
            "shipped_date": "2026-12-01",
            "expected_return_date": "2027-01-15",
            "shipping_fee": "40",
            "insurance_fee": "10",
            "handling_fee": "10",
            "notes": "Updated note",
        },
        content_type="application/json",
        **headers,
    )
    assert patched.status_code == 200
    assert patched.json()["service"] == "PCGS"
    assert patched.json()["submission_number"] == "PCGS-99"
    assert Decimal(patched.json()["lines"][0]["allocated_batch_fee"]) == Decimal("30.00")

    # Invalid service on patch rejected
    bad_svc = api_client.patch(
        f"{BASE}/batches/{batch_id}",
        data={"service": "NOPE"},
        content_type="application/json",
        **headers,
    )
    assert bad_svc.status_code == 400

    # Remove line b -> line a gets full 60 allocated
    removed = api_client.delete(f"{BASE}/batches/{batch_id}/lines/{line_b_id}", **headers)
    assert removed.status_code == 200
    assert len(removed.json()["lines"]) == 1
    assert Decimal(removed.json()["lines"][0]["allocated_batch_fee"]) == Decimal("60.00")

    # Cancel batch -> lines become CANCELLED; return/edit/remove-line rejected
    cancelled = api_client.post(
        f"{BASE}/batches/{batch_id}/status",
        data={"status": "CANCELLED"},
        content_type="application/json",
        **headers,
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
    assert cancelled.json()["lines"][0]["status"] == "CANCELLED"

    assert api_client.post(
        f"{BASE}/batches/{batch_id}/lines/{line_a_id}/return",
        data={"returned_grade": "MS65", "returned_cert_number": "123"},
        content_type="application/json",
        **headers,
    ).status_code == 400
    assert api_client.patch(
        f"{BASE}/batches/{batch_id}",
        data={"notes": "Nope"},
        content_type="application/json",
        **headers,
    ).status_code == 400
    assert api_client.delete(f"{BASE}/batches/{batch_id}/lines/{line_a_id}", **headers).status_code == 400

    # Reopen to DRAFT -> lines restored to PENDING
    reopened = api_client.post(
        f"{BASE}/batches/{batch_id}/status",
        data={"status": "DRAFT"},
        content_type="application/json",
        **headers,
    )
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "DRAFT"
    assert reopened.json()["lines"][0]["status"] == "PENDING"

    # Re-add b, advance to SHIPPED -> sets shipped_date and lines become SUBMITTED; add_line rejected
    assert api_client.post(
        f"{BASE}/batches/{batch_id}/lines",
        data={"item_id": str(b.id), "declared_value": "200", "grading_fee": "25"},
        content_type="application/json",
        **headers,
    ).status_code == 201
    # Clear shipped_date to verify SHIPPED auto-populates today
    GradingSubmissionBatch.objects.filter(id=batch_id).update(shipped_date=None)
    shipped = api_client.post(
        f"{BASE}/batches/{batch_id}/status",
        data={"status": "SHIPPED"},
        content_type="application/json",
        **headers,
    )
    assert shipped.status_code == 200
    assert shipped.json()["shipped_date"] is not None
    assert all(line["status"] == "SUBMITTED" for line in shipped.json()["lines"])
    assert api_client.post(
        f"{BASE}/batches/{batch_id}/lines",
        data={"item_id": str(a.id), "declared_value": "100", "grading_fee": "10"},
        content_type="application/json",
        **headers,
    ).status_code == 400

    # Return line a -> duplicate return, remove returned line, and cancel batch rejected
    ret_a = api_client.post(
        f"{BASE}/batches/{batch_id}/lines/{line_a_id}/return",
        data={"returned_grade": "MS66", "returned_cert_number": "999888"},
        content_type="application/json",
        **headers,
    )
    assert ret_a.status_code == 200
    assert api_client.post(
        f"{BASE}/batches/{batch_id}/lines/{line_a_id}/return",
        data={"returned_grade": "MS66", "returned_cert_number": "999888"},
        content_type="application/json",
        **headers,
    ).status_code == 400
    assert api_client.delete(f"{BASE}/batches/{batch_id}/lines/{line_a_id}", **headers).status_code == 400
    assert api_client.post(
        f"{BASE}/batches/{batch_id}/status",
        data={"status": "CANCELLED"},
        content_type="application/json",
        **headers,
    ).status_code == 400

    # Delete batch with returned line succeeds, preserves CollectionItems and rolled-up grade/cert
    deleted = api_client.delete(f"{BASE}/batches/{batch_id}", **headers)
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert deleted.json()["had_returned_lines"] is True
    assert not GradingSubmissionBatch.objects.filter(id=batch_id).exists()
    a.refresh_from_db()
    b.refresh_from_db()
    assert a.cert_number == "999888" and a.grade == "MS66"

    # Delete draft batch reports had_returned_lines=False
    draft = api_client.post(
        f"{BASE}/batches",
        data={"service": "NGC", "lines": [{"item_id": str(b.id)}]},
        content_type="application/json",
        **headers,
    )
    assert draft.status_code == 201
    draft_del = api_client.delete(f"{BASE}/batches/{draft.json()['id']}", **headers)
    assert draft_del.status_code == 200
    assert draft_del.json()["had_returned_lines"] is False
    assert CollectionItem.objects.filter(id=b.id).exists()
