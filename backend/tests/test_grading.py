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
