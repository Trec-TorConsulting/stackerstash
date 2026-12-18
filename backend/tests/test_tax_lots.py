"""Tax-lot ledger: FIFO/LIFO/Specific-ID, IRC 408(m) math, Form 8949 exports, Jan 1 snapshots."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from apps.accounts.models import AccountSubscription, PlanTier, Workspace
from apps.catalog.models import CollectionItem
from apps.tax import calc
from apps.tax.backfill import backfill_acquisition_lots
from apps.tax.models import AcquisitionLot, AnnualTaxSnapshot, LotAllocation, TaxDisposition
from apps.tax.services import (
    TaxValidationError,
    capture_all_annual_snapshots,
    capture_annual_snapshot,
    compute_tax_summary,
    form_1099b_flag,
    plan_disposition,
    record_disposition,
    select_lots,
)
from apps.tax.tasks import capture_annual_tax_snapshots_task


def _h(token, ws=None):
    h = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        h["HTTP_X_WORKSPACE_ID"] = str(ws)
    return h


def _post(client, url, token, body, ws=None):
    return client.post(url, data=body, content_type="application/json", **_h(token, ws))


def _tier(user, tier):
    AccountSubscription.objects.update_or_create(
        user=user,
        defaults={
            "tier": tier,
            "source": AccountSubscription.Source.ADMIN_OVERRIDE,
            "status": AccountSubscription.Status.ACTIVE,
        },
    )


def _tube(ws, **kw):
    """20 Silver Eagles: Lot 1 = 10 @ $28 (2024-01-10), Lot 2 = 10 @ $32 (2025-02-15)."""
    defaults = dict(
        workspace=ws,
        title="American Silver Eagle",
        category=CollectionItem.Category.COIN,
        metal_type=CollectionItem.MetalType.SILVER,
        quantity=20,
        purchase_price=Decimal("600.00"),
    )
    defaults.update(kw)
    item = CollectionItem.objects.create(**defaults)
    lot1 = AcquisitionLot.objects.create(
        workspace=ws, item=item, quantity_acquired=10, quantity_remaining=10,
        unit_cost=Decimal("28"), acquired_date=date(2024, 1, 10),
    )
    lot2 = AcquisitionLot.objects.create(
        workspace=ws, item=item, quantity_acquired=10, quantity_remaining=10,
        unit_cost=Decimal("32"), acquired_date=date(2025, 2, 15),
    )
    return item, lot1, lot2


def _sell(item, method="FIFO", qty=5, price="38", fees="0", day=date(2025, 6, 1), specific=None):
    plan = plan_disposition(
        item=item, method=method, quantity=qty, unit_price=Decimal(price),
        fees=Decimal(fees), disposed_date=day, specific=specific,
    )
    return plan, record_disposition(plan)


# ------------------------------------------------------------------ calc


def test_term_classification_and_labels():
    assert calc.classify_term(date(2024, 1, 1), date(2024, 12, 31)) == "SHORT"
    assert calc.classify_term(date(2024, 1, 1), date(2024, 12, 30)) == "SHORT"
    assert calc.classify_term(date(2024, 1, 1), date(2025, 1, 1)) == "LONG"  # 366 days
    assert calc.classify_term(date(2023, 1, 1), date(2024, 1, 1)) == "SHORT"  # exactly 365 days
    assert calc.classify_term(None, date(2025, 1, 1)) == "UNKNOWN_TERM"
    assert calc.holding_days(None, date(2025, 1, 1)) is None
    assert calc.term_label("LONG") == "Long" and calc.term_label("SHORT") == "Short"
    assert "UNKNOWN_TERM" in calc.term_label("UNKNOWN_TERM")


def test_long_term_collectibles_tax_with_niit_matches_spec():
    est = calc.estimate_tax(Decimal("1000.00"), "LONG", Decimal("0.37"), niit_enabled=True)
    assert est.income_tax == Decimal("280.00")
    assert est.niit == Decimal("38.00")
    assert est.total == Decimal("318.00")


def test_rate_cap_only_applies_to_long_term_and_losses_are_untaxed():
    assert calc.applicable_rate("LONG", Decimal("0.22")) == Decimal("0.22")
    assert calc.applicable_rate("LONG", Decimal("0.35")) == Decimal("0.28")
    assert calc.applicable_rate("SHORT", Decimal("0.35")) == Decimal("0.35")
    assert calc.applicable_rate("UNKNOWN_TERM", Decimal("0.35")) == Decimal("0.35")
    zero = calc.estimate_tax(Decimal("-50"), "SHORT", Decimal("0.24"), niit_enabled=True)
    assert zero.total == Decimal("0.00")
    no_niit = calc.estimate_tax(Decimal("100"), "SHORT", Decimal("0.24"), niit_enabled=False)
    assert no_niit.total == Decimal("24.00")


def test_year_estimate_nets_short_and_long_buckets():
    both = calc.estimate_year_tax(
        short_gain=Decimal("100"), long_gain=Decimal("1000"), marginal_rate=Decimal("0.35"), niit_enabled=False
    )
    assert both["short_term_tax"] == Decimal("35.00") and both["long_term_tax"] == Decimal("280.00")
    st_loss = calc.estimate_year_tax(
        short_gain=Decimal("-200"), long_gain=Decimal("1000"), marginal_rate=Decimal("0.35"), niit_enabled=False
    )
    assert st_loss["taxable_long_gain"] == Decimal("800.00") and st_loss["taxable_short_gain"] == Decimal("0.00")
    lt_loss = calc.estimate_year_tax(
        short_gain=Decimal("500"), long_gain=Decimal("-200"), marginal_rate=Decimal("0.24"), niit_enabled=True
    )
    assert lt_loss["taxable_short_gain"] == Decimal("300.00")
    assert lt_loss["niit"] == Decimal("11.40")
    wiped = calc.estimate_year_tax(
        short_gain=Decimal("-500"), long_gain=Decimal("200"), marginal_rate=Decimal("0.24"), niit_enabled=True
    )
    assert wiped["total"] == Decimal("0.00")


# ------------------------------------------------------------------ engine


@pytest.mark.django_db
def test_fifo_partial_sale_from_two_lots(user_a):
    _, ws, _ = user_a
    item, lot1, lot2 = _tube(ws)
    plan, disp = _sell(item)
    lot1.refresh_from_db()
    lot2.refresh_from_db()
    item.refresh_from_db()
    assert lot1.quantity_remaining == 5 and lot2.quantity_remaining == 10
    assert item.quantity == 15 and item.status == CollectionItem.Status.IN_COLLECTION
    assert plan.realized_gain == Decimal("50.00")
    assert disp.allocations.get().term == "LONG"  # lot 1 held 508 days
    # Remaining cost basis is carried on the item (5 @ 28 + 10 @ 32).
    assert item.purchase_price == Decimal("460.00")


@pytest.mark.django_db
def test_lifo_takes_newest_lot_first(user_a):
    _, ws, _ = user_a
    item, lot1, lot2 = _tube(ws)
    plan, _ = _sell(item, method="LIFO")
    assert [a.lot.id for a in plan.allocations] == [lot2.id]
    assert plan.realized_gain == Decimal("30.00")


@pytest.mark.django_db
def test_specific_id_preserves_other_lot(user_a):
    _, ws, _ = user_a
    item, lot1, lot2 = _tube(ws)
    plan, disp = _sell(item, method="SPECIFIC_ID", specific=[(str(lot2.id), 5)])
    lot1.refresh_from_db()
    lot2.refresh_from_db()
    assert lot1.quantity_remaining == 10 and lot2.quantity_remaining == 5
    assert plan.realized_gain == Decimal("30.00")
    assert disp.allocations.get().lot_id == lot2.id


@pytest.mark.django_db
def test_sale_spanning_lots_and_full_sale_transitions_to_sold(user_a):
    _, ws, _ = user_a
    item, lot1, lot2 = _tube(ws)
    plan, disp = _sell(item, qty=20, price="40.01", fees="10.01", day=date(2025, 6, 1))
    assert len(plan.allocations) == 2
    assert plan.gross_proceeds == Decimal("800.20")
    assert sum(a.proceeds for a in plan.allocations) == Decimal("800.20")
    assert sum(a.selling_fees for a in plan.allocations) == Decimal("10.01")
    item.refresh_from_db()
    assert item.status == CollectionItem.Status.SOLD and item.quantity == 0
    assert item.sold_date == date(2025, 6, 1)
    assert item.sold_price == Decimal("790.19")
    assert item.purchase_price == Decimal("600.00")
    assert {a.term for a in disp.allocations.all()} == {"LONG", "SHORT"}


@pytest.mark.django_db
def test_rounding_remainder_is_absorbed_by_final_units(user_a):
    _, ws, _ = user_a
    item = CollectionItem.objects.create(workspace=ws, title="Odd lot", quantity=3, purchase_price=Decimal("100.00"))
    lot = AcquisitionLot.objects.create(
        workspace=ws, item=item, quantity_acquired=3, quantity_remaining=3,
        unit_cost=Decimal("33.333333"), acquired_date=date(2025, 1, 1),
    )
    _sell(item, qty=1, price="40")
    _sell(item, qty=2, price="40")
    total_basis = sum(a.cost_basis for a in LotAllocation.objects.filter(lot=lot))
    assert total_basis == Decimal("100.00")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "kwargs",
    [
        dict(method="BOGUS"),
        dict(qty=0),
        dict(qty=21),
        dict(method="SPECIFIC_ID"),
        dict(price="-1"),
        dict(fees="-1"),
    ],
)
def test_disposition_validation_errors(user_a, kwargs):
    _, ws, _ = user_a
    item, *_ = _tube(ws)
    with pytest.raises(TaxValidationError):
        plan_disposition(
            item=item,
            method=kwargs.get("method", "FIFO"),
            quantity=kwargs.get("qty", 5),
            unit_price=Decimal(kwargs.get("price", "38")),
            fees=Decimal(kwargs.get("fees", "0")),
            disposed_date=date(2025, 6, 1),
        )


@pytest.mark.django_db
def test_specific_id_validation_errors(user_a):
    _, ws, _ = user_a
    item, lot1, lot2 = _tube(ws)
    other_item, other_lot, _ = _tube(ws, title="Other")
    open_lots = [lot1, lot2]
    with pytest.raises(TaxValidationError, match="only once"):
        select_lots(open_lots, method="SPECIFIC_ID", quantity=4, specific=[(str(lot1.id), 2), (str(lot1.id), 2)])
    with pytest.raises(TaxValidationError, match="unavailable"):
        select_lots(open_lots, method="SPECIFIC_ID", quantity=2, specific=[(str(other_lot.id), 2)])
    with pytest.raises(TaxValidationError, match="greater than zero"):
        select_lots(open_lots, method="SPECIFIC_ID", quantity=1, specific=[(str(lot1.id), 0), (str(lot2.id), 1)])
    with pytest.raises(TaxValidationError, match="exceeds"):
        select_lots(open_lots, method="SPECIFIC_ID", quantity=11, specific=[(str(lot1.id), 11)])
    with pytest.raises(TaxValidationError, match="sum"):
        select_lots(open_lots, method="SPECIFIC_ID", quantity=5, specific=[(str(lot1.id), 2)])


@pytest.mark.django_db
def test_cannot_sell_before_acquisition_or_when_sold_or_wishlist(user_a):
    _, ws, _ = user_a
    item, *_ = _tube(ws)
    with pytest.raises(TaxValidationError, match="before"):
        plan_disposition(
            item=item, method="LIFO", quantity=1, unit_price=Decimal("1"),
            fees=Decimal("0"), disposed_date=date(2025, 1, 1),
        )
    for status in (CollectionItem.Status.SOLD, CollectionItem.Status.WISHLIST):
        item.status = status
        with pytest.raises(TaxValidationError, match="currently hold"):
            plan_disposition(
                item=item, method="FIFO", quantity=1, unit_price=Decimal("1"),
                fees=Decimal("0"), disposed_date=date(2026, 1, 1),
            )


@pytest.mark.django_db
def test_record_disposition_detects_stale_lot_balance(user_a):
    _, ws, _ = user_a
    item, lot1, _ = _tube(ws)
    plan = plan_disposition(
        item=item, method="FIFO", quantity=10, unit_price=Decimal("38"),
        fees=Decimal("0"), disposed_date=date(2025, 6, 1),
    )
    AcquisitionLot.objects.filter(pk=lot1.pk).update(quantity_remaining=2)
    with pytest.raises(TaxValidationError, match="changed"):
        record_disposition(plan)


@pytest.mark.django_db
def test_undated_lot_is_unknown_term_and_sorted_oldest_for_fifo(user_a):
    _, ws, _ = user_a
    item = CollectionItem.objects.create(workspace=ws, title="Mystery", quantity=2, purchase_price=None)
    plan, _ = _sell(item, qty=1, price="10")  # lazily creates the opening lot
    lot = AcquisitionLot.objects.get(item=item)
    assert lot.basis_unknown and lot.unit_cost == 0 and lot.quantity_remaining == 1
    assert plan.allocations[0].term == "UNKNOWN_TERM"
    item.refresh_from_db()
    assert item.purchase_price is None  # unknown basis is never invented
    summary = compute_tax_summary(ws, 2025)
    assert summary["basis_unknown_rows"] == 1 and summary["unknown_term"]["count"] == 1


@pytest.mark.django_db
def test_wishlist_and_zero_quantity_items_get_no_lots(user_a):
    from apps.tax.services import create_lot, ensure_lots_for_item

    _, ws, _ = user_a
    wish = CollectionItem.objects.create(workspace=ws, title="Want", status="WISHLIST", quantity=1)
    empty = CollectionItem.objects.create(workspace=ws, title="Empty", quantity=0)
    ensure_lots_for_item(wish)
    ensure_lots_for_item(empty)
    assert AcquisitionLot.objects.count() == 0
    with pytest.raises(TaxValidationError):
        create_lot(item=wish, quantity=1, unit_cost=Decimal("1"), fees=Decimal("0"), acquired_date=None)
    with pytest.raises(TaxValidationError):
        create_lot(item=empty, quantity=0, unit_cost=Decimal("1"), fees=Decimal("0"), acquired_date=None)
    with pytest.raises(TaxValidationError):
        create_lot(item=empty, quantity=1, unit_cost=Decimal("-1"), fees=Decimal("0"), acquired_date=None)


@pytest.mark.django_db
def test_form_1099b_awareness_heuristic(user_a):
    _, ws, _ = user_a
    kilo = CollectionItem(
        workspace=ws, title="Gold kilo", category="BAR", metal_type="GOLD", fine_troy_oz=Decimal("32.1507")
    )
    assert form_1099b_flag(kilo, 1)
    krugs = CollectionItem(
        workspace=ws, title="Krugerrand", category="COIN", metal_type="GOLD", fine_troy_oz=Decimal("1")
    )
    assert form_1099b_flag(krugs, 25) and not form_1099b_flag(krugs, 24)
    silver_bar = CollectionItem(
        workspace=ws, title="1000 oz bar", category="BAR", metal_type="SILVER", fine_troy_oz=Decimal("1000")
    )
    assert form_1099b_flag(silver_bar, 1)
    ase = CollectionItem(workspace=ws, title="ASE", category="COIN", metal_type="SILVER", fine_troy_oz=Decimal("1"))
    assert not form_1099b_flag(ase, 5)


# ------------------------------------------------------------------ backfill


@pytest.mark.django_db
def test_backfill_is_idempotent_and_handles_sold_and_wishlist(user_a):
    _, ws, _ = user_a
    held = CollectionItem.objects.create(
        workspace=ws, title="Held", quantity=4, purchase_price=Decimal("100.00"), purchase_date=date(2024, 5, 5)
    )
    sold = CollectionItem.objects.create(
        workspace=ws, title="Sold", quantity=2, status="SOLD", purchase_price=Decimal("50.00")
    )
    CollectionItem.objects.create(workspace=ws, title="Wish", status="WISHLIST", quantity=1)
    CollectionItem.objects.create(workspace=ws, title="Zero", quantity=0)
    assert backfill_acquisition_lots(CollectionItem, AcquisitionLot) == 2
    assert backfill_acquisition_lots(CollectionItem, AcquisitionLot) == 0
    lot = AcquisitionLot.objects.get(item=held)
    assert (lot.quantity_acquired, lot.quantity_remaining) == (4, 4)
    assert lot.unit_cost == Decimal("25.000000") and lot.acquired_date == date(2024, 5, 5)
    sold_lot = AcquisitionLot.objects.get(item=sold)
    assert sold_lot.quantity_remaining == 0 and sold_lot.quantity_acquired == 2


# ------------------------------------------------------------------ API


@pytest.mark.django_db
def test_dispose_endpoint_fifo_and_simulate(api_client, user_a):
    _, ws, token = user_a
    item, lot1, lot2 = _tube(ws)
    body = {
        "item_id": str(item.id), "quantity": 5, "unit_price": "38.00",
        "method": "FIFO", "disposed_date": "2025-06-01",
    }
    sim = _post(api_client, "/api/v1/tax/dispose", token, {**body, "simulate": True})
    assert sim.status_code == 200
    assert sim.json()["simulated"] is True and Decimal(sim.json()["realized_gain"]) == Decimal("50.00")
    assert sim.json()["remaining_quantity"] == 15
    lot1.refresh_from_db()
    assert lot1.quantity_remaining == 10 and TaxDisposition.objects.count() == 0

    resp = _post(api_client, "/api/v1/tax/dispose", token, body)
    assert resp.status_code == 200
    data = resp.json()
    assert data["simulated"] is False and data["disposition_id"]
    assert data["remaining_quantity"] == 15 and data["item_status"] == "IN_COLLECTION"
    assert data["allocations"][0]["term"] == "LONG"
    assert data["form_1099b_notice"] is None and "advice" in data["disclaimer"]


@pytest.mark.django_db
def test_dispose_endpoint_specific_id_and_full_sale_simulation(api_client, user_a):
    _, ws, token = user_a
    item, lot1, lot2 = _tube(ws)
    resp = _post(api_client, "/api/v1/tax/dispose", token, {
        "item_id": str(item.id), "quantity": 5, "unit_price": "38", "method": "SPECIFIC_ID",
        "disposed_date": "2025-06-01", "allocations": [{"lot_id": str(lot2.id), "quantity": 5}],
    })
    assert resp.status_code == 200 and Decimal(resp.json()["realized_gain"]) == Decimal("30.00")
    sim = _post(api_client, "/api/v1/tax/dispose", token, {
        "item_id": str(item.id), "quantity": 15, "unit_price": "38", "simulate": True,
        "disposed_date": "2025-06-02",
    })
    assert sim.json()["remaining_quantity"] == 0 and sim.json()["item_status"] == "SOLD"


@pytest.mark.django_db
def test_dispose_endpoint_errors_and_permissions(api_client, user_a, user_b, viewer_user):
    _, ws, token = user_a
    _, _, other_token = user_b
    _, _, viewer_token = viewer_user
    item, *_ = _tube(ws)
    body = {"item_id": str(item.id), "quantity": 5, "unit_price": "38", "disposed_date": "2025-06-01"}
    assert _post(api_client, "/api/v1/tax/dispose", token, {**body, "quantity": 99}).status_code == 400
    assert _post(api_client, "/api/v1/tax/dispose", token, {**body, "method": "NOPE"}).status_code == 400
    too_many = [{"lot_id": str(item.id), "quantity": 1}] * 201
    assert _post(api_client, "/api/v1/tax/dispose", token, {**body, "allocations": too_many}).status_code == 400
    assert _post(api_client, "/api/v1/tax/dispose", other_token, body).status_code == 404
    assert _post(api_client, "/api/v1/tax/dispose", viewer_token, body, ws=ws.id).status_code == 403
    assert api_client.post("/api/v1/tax/dispose", data=body, content_type="application/json").status_code == 401


@pytest.mark.django_db
def test_lots_endpoints(api_client, user_a, user_b, viewer_user):
    _, ws, token = user_a
    _, _, other_token = user_b
    _, _, viewer_token = viewer_user
    legacy = CollectionItem.objects.create(
        workspace=ws, title="Legacy", quantity=3, purchase_price=Decimal("90.00"), purchase_date=date(2024, 1, 1)
    )
    listing = api_client.get(f"/api/v1/tax/lots?item_id={legacy.id}", **_h(token)).json()
    assert len(listing) == 1 and listing[0]["quantity_remaining"] == 3
    assert Decimal(listing[0]["unit_cost"]) == Decimal("30") and Decimal(listing[0]["remaining_basis"]) == Decimal("90.00")

    created = _post(api_client, "/api/v1/tax/lots", token, {
        "item_id": str(legacy.id), "quantity": 2, "unit_cost": "40", "fees": "1.50",
        "acquired_date": "2025-03-03", "receipt_reference": "INV-1", "serial_note": "SN123",
    })
    assert created.status_code == 201
    assert Decimal(created.json()["total_basis"]) == Decimal("81.50")
    legacy.refresh_from_db()
    assert legacy.quantity == 5 and legacy.purchase_price == Decimal("171.50")

    assert len(api_client.get("/api/v1/tax/lots", **_h(token)).json()) == 2
    assert api_client.get(f"/api/v1/tax/lots?item_id={legacy.id}", **_h(other_token)).status_code == 404
    assert _post(api_client, "/api/v1/tax/lots", token, {"item_id": str(legacy.id), "quantity": 0, "unit_cost": "1"}).status_code == 400
    assert _post(api_client, "/api/v1/tax/lots", viewer_token, {"item_id": str(legacy.id), "quantity": 1, "unit_cost": "1"}, ws=ws.id).status_code == 403

    _sell(legacy, qty=5, price="50", day=date(2025, 9, 1))
    assert api_client.get("/api/v1/tax/lots", **_h(token)).json() == []
    assert len(api_client.get("/api/v1/tax/lots?include_empty=true", **_h(token)).json()) == 2


@pytest.mark.django_db
def test_summary_endpoint_and_estimates(api_client, user_a):
    _, ws, token = user_a
    item, *_ = _tube(ws)
    _sell(item, qty=15, price="38", fees="3.00", day=date(2025, 6, 1))
    resp = api_client.get("/api/v1/tax/summary?year=2025&marginal_rate=0.35&niit=true", **_h(token))
    assert resp.status_code == 200
    data = resp.json()
    # 10 @ 28 + 5 @ 32 = 440 basis; proceeds 570; fees 3 -> gain 127
    assert Decimal(data["total_gain_loss"]) == Decimal("127.00")
    assert data["short_term"]["count"] == 1 and data["long_term"]["count"] == 1
    assert Decimal(data["estimated_tax"]["short_term_tax"]) == Decimal("10.15")
    assert Decimal(data["estimated_tax"]["long_term_tax"]) == Decimal("27.44")
    assert Decimal(data["estimated_tax"]["niit"]) == Decimal("4.82")
    assert len(data["dispositions"]) == 1 and 2025 in data["available_years"]
    assert data["export_allowed"] is False

    for bad in ("year=1800", "year=2025&marginal_rate=2"):
        assert api_client.get(f"/api/v1/tax/summary?{bad}", **_h(token)).status_code == 400


@pytest.mark.django_db
def test_long_term_bucket_in_summary(api_client, user_a):
    _, ws, token = user_a
    item, *_ = _tube(ws)
    _sell(item, qty=5, price="48", day=date(2026, 2, 1))  # lot 1 acquired 2024-01-10 -> 753 days
    data = api_client.get("/api/v1/tax/summary?year=2026&marginal_rate=0.37", **_h(token)).json()
    assert data["long_term"]["count"] == 1 and Decimal(data["long_term"]["gain_loss"]) == Decimal("100.00")
    assert Decimal(data["estimated_tax"]["long_term_tax"]) == Decimal("28.00")


# ------------------------------------------------------------------ exports


@pytest.mark.django_db
def test_export_is_gated_to_unlimited_and_dedicated(api_client, user_a, settings):
    owner, ws, token = user_a
    item, *_ = _tube(ws)
    _sell(item)
    url = "/api/v1/tax/form-8949/export?year=2025"
    for tier in (PlanTier.FREE, PlanTier.PLUS):
        _tier(owner, tier)
        resp = api_client.get(url, **_h(token))
        assert resp.status_code == 402
        body = resp.json()
        assert body["code"] == "PLAN_LIMIT_REACHED" and body["limit_type"] == "tax_export"
    for tier in (PlanTier.UNLIMITED, PlanTier.DEALER_PRO):
        _tier(owner, tier)
        assert api_client.get(url, **_h(token)).status_code == 200
    _tier(owner, PlanTier.FREE)
    settings.BILLING_ENFORCE_TIERS = False
    assert api_client.get(url, **_h(token)).status_code == 200
    assert api_client.get("/api/v1/tax/summary?year=2025", **_h(token)).json()["export_allowed"] is True


@pytest.mark.django_db
def test_export_csv_columns_adjustments_and_formula_safety(api_client, user_a):
    owner, ws, token = user_a
    _tier(owner, PlanTier.UNLIMITED)
    item, *_ = _tube(ws, title="=HYPERLINK(\"http://evil\")")
    _sell(item, qty=15, price="38", fees="3.00", day=date(2026, 2, 1))
    resp = api_client.get("/api/v1/tax/form-8949/export?year=2026&format=csv", **_h(token))
    assert resp.status_code == 200 and resp["Content-Type"].startswith("text/csv")
    assert "stackerstash-form-8949-2026.csv" in resp["Content-Disposition"]
    import csv as csvmod
    import io

    rows = list(csvmod.reader(io.StringIO(resp.content.decode())))
    assert rows[0] == [
        "Description of Property", "Date Acquired", "Date Sold or Disposed", "Proceeds (Sales Price)",
        "Cost or Other Basis", "Adjustment Code", "Amount of Adjustment", "Gain or (Loss)",
        "Term (Short/Long)", "Collectible 28% Flag",
    ]
    assert len(rows) == 3
    assert rows[1][0] == '10 x =HYPERLINK("http://evil")'  # quantity prefix keeps it from being a formula
    assert rows[1][1] == "01/10/2024" and rows[1][2] == "02/01/2026"
    assert rows[1][5] == "E" and rows[1][8] == "Long" and rows[1][9] == "Y"
    assert rows[2][8] == "Short"
    assert sum(Decimal(r[6]) for r in rows[1:]) == Decimal("-3.00")


@pytest.mark.django_db
def test_export_csv_flags_unknown_term_and_unknown_basis(api_client, user_a):
    owner, ws, token = user_a
    _tier(owner, PlanTier.UNLIMITED)
    item = CollectionItem.objects.create(workspace=ws, title="Mystery", quantity=1)
    _sell(item, qty=1, price="10", day=date(2026, 5, 5))
    body = api_client.get("/api/v1/tax/form-8949/export?year=2026", **_h(token)).content.decode()
    assert "UNKNOWN_TERM (Verify Date)" in body and "cost basis unknown" in body


@pytest.mark.django_db
def test_export_pdf_and_validation(api_client, user_a):
    owner, ws, token = user_a
    _tier(owner, PlanTier.UNLIMITED)
    item, *_ = _tube(ws, title="Eagle <b>& co</b>")
    _sell(item, qty=15, price="38", fees="3", day=date(2026, 2, 1))
    resp = api_client.get("/api/v1/tax/form-8949/export?year=2026&format=pdf&niit=true", **_h(token))
    assert resp.status_code == 200 and resp["Content-Type"] == "application/pdf"
    assert resp.content.startswith(b"%PDF") and "schedule-d-2026.pdf" in resp["Content-Disposition"]
    empty = api_client.get("/api/v1/tax/form-8949/export?year=2024&format=pdf", **_h(token))
    assert empty.status_code == 200 and empty.content.startswith(b"%PDF")
    assert api_client.get("/api/v1/tax/form-8949/export?year=2026&format=xls", **_h(token)).status_code == 400
    assert api_client.get("/api/v1/tax/form-8949/export?year=1800", **_h(token)).status_code == 400
    assert api_client.get("/api/v1/tax/form-8949/export?year=2026&marginal_rate=5", **_h(token)).status_code == 400


# ------------------------------------------------------------------ snapshots


@pytest.mark.django_db
def test_annual_snapshot_task_is_idempotent_and_excludes_sold(user_a, user_b):
    _, ws, _ = user_a
    CollectionItem.objects.create(
        workspace=ws, title="Held", quantity=2, purchase_price=Decimal("50.00"), market_value_unit=Decimal("30.00")
    )
    CollectionItem.objects.create(workspace=ws, title="No basis", quantity=1)
    CollectionItem.objects.create(workspace=ws, title="Gone", quantity=1, status="SOLD")
    first = capture_annual_tax_snapshots_task(2027)
    assert first["created"] == Workspace.objects.count() and first["skipped"] == 0
    snap = AnnualTaxSnapshot.objects.get(workspace=ws, year=2027)
    assert snap.snapshot_at == datetime(2027, 1, 1, tzinfo=UTC)
    assert snap.item_count == 2 and snap.total_quantity == 3
    assert snap.total_cost_basis == Decimal("50.00") and snap.total_market_value == Decimal("60.00")
    assert capture_all_annual_snapshots(2027)["created"] == 0
    default_year = capture_annual_tax_snapshots_task()
    assert default_year["year"] == datetime.now(UTC).year


@pytest.mark.django_db
def test_snapshot_endpoints(api_client, user_a, viewer_user):
    _, ws, token = user_a
    _, _, viewer_token = viewer_user
    CollectionItem.objects.create(workspace=ws, title="Held", quantity=1, purchase_price=Decimal("10"))
    created = api_client.post("/api/v1/tax/snapshots/2026", **_h(token))
    assert created.status_code == 201
    again = api_client.post("/api/v1/tax/snapshots/2026", **_h(token))
    assert again.status_code == 200 and again.json()["id"] == created.json()["id"]
    assert api_client.post("/api/v1/tax/snapshots/1800", **_h(token)).status_code == 400
    assert api_client.post("/api/v1/tax/snapshots/2026", **_h(viewer_token, ws.id)).status_code == 403
    listing = api_client.get("/api/v1/tax/snapshots", **_h(token)).json()
    assert [s["year"] for s in listing] == [2026]
    detail = api_client.get("/api/v1/tax/snapshots/2026", **_h(token)).json()
    assert detail["lines"][0]["title"] == "Held"
    assert api_client.get("/api/v1/tax/snapshots/2020", **_h(token)).status_code == 404
    summary = api_client.get("/api/v1/tax/summary?year=2026", **_h(token)).json()
    assert [s["year"] for s in summary["snapshots"]] == [2026]


@pytest.mark.django_db
def test_celery_beat_schedules_jan_1_snapshot(settings):
    entry = settings.CELERY_BEAT_SCHEDULE["capture-annual-tax-snapshots-jan-1-utc"]
    assert entry["task"] == "apps.tax.tasks.capture_annual_tax_snapshots_task"
    sched = entry["schedule"]
    assert sched.hour == {0} and sched.minute == {0} and sched.day_of_month == {1} and sched.month_of_year == {1}


@pytest.mark.django_db
def test_item_deletion_keeps_disposition_history(user_a):
    _, ws, _ = user_a
    item, *_ = _tube(ws)
    _sell(item)
    item.delete()
    alloc = LotAllocation.objects.get()
    assert alloc.lot is None and alloc.cost_basis == Decimal("140.00")
    assert TaxDisposition.objects.get().description == "American Silver Eagle"


def test_csv_export_neutralizes_formula_cells():
    from types import SimpleNamespace

    from apps.tax.exports import build_form_8949_csv

    alloc = SimpleNamespace(
        quantity="=cmd|' /C calc'!A0",
        disposition=SimpleNamespace(description="@evil", disposed_date=date(2026, 1, 2)),
        basis_unknown=False,
        selling_fees=Decimal("0"),
        acquired_date=None,
        proceeds=Decimal("-5"),
        cost_basis=Decimal("1"),
        gain_loss=Decimal("-6"),
        term="SHORT",
        is_collectible_28=False,
    )
    out = build_form_8949_csv([alloc]).splitlines()[1]
    assert out.startswith("'=cmd")
    assert ",-5.00," in out and ",-6.00," in out and out.endswith(",Short,N")


@pytest.mark.django_db
def test_model_string_representations_and_pdf_without_summary(user_a):
    from apps.tax.exports import build_schedule_d_pdf

    _, ws, _ = user_a
    item, lot1, _ = _tube(ws)
    _, disp = _sell(item)
    snap, _ = capture_annual_snapshot(ws, 2026)
    assert "10/10" in str(lot1) and "American Silver Eagle x5" in str(disp) and "2026" in str(snap)
    assert build_schedule_d_pdf(LotAllocation.objects.all(), year=2025).startswith(b"%PDF")


@pytest.mark.django_db
def test_manual_quantity_increase_is_reconciled_into_unknown_basis_lot(user_a):
    from apps.tax.services import ensure_lots_for_item

    _, ws, _ = user_a
    item, *_ = _tube(ws)
    item.quantity = 23
    item.save()
    ensure_lots_for_item(item)
    extra = AcquisitionLot.objects.get(item=item, basis_unknown=True)
    assert extra.quantity_remaining == 3 and extra.acquired_date is None
    ensure_lots_for_item(item)  # idempotent
    assert AcquisitionLot.objects.filter(item=item).count() == 3
