"""Portfolio history snapshots, history API tier gating, allocation drift, and GSR swap math."""

from __future__ import annotations

import json
from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import AccountSubscription, PlanTier
from apps.catalog.models import CollectionItem
from apps.valuation.analytics import (
    compute_allocation_drift,
    downsample_points,
    simulate_gsr_swap,
    snapshot_all_vaults,
    upsert_vault_snapshot,
    utc_today,
    validate_allocation_targets,
    weighted_avg_cost_by_metal,
)
from apps.valuation.models import SpotPriceSnapshot, VaultAllocationTarget, VaultValuationSnapshot
from apps.valuation.tasks import snapshot_vault_valuations_task


def _h(token, ws=None):
    h = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        h["HTTP_X_WORKSPACE_ID"] = str(ws)
    return h


def _upgrade(user, tier=PlanTier.PLUS):
    AccountSubscription.objects.update_or_create(
        user=user,
        defaults={
            "tier": tier,
            "source": AccountSubscription.Source.STRIPE,
            "status": AccountSubscription.Status.ACTIVE,
        },
    )


def _spots(gold="2400", silver="30", platinum="1000"):
    for metal, price in (("GOLD", gold), ("SILVER", silver), ("PLATINUM", platinum)):
        SpotPriceSnapshot.objects.create(metal_type=metal, price_usd_per_troy_oz=Decimal(price))


def _bullion(ws, metal="SILVER", oz="10", qty=1, price="300.00", melt="300.00", market=None, **kw):
    return CollectionItem.objects.create(
        workspace=ws,
        title=f"{metal} lot",
        metal_type=metal,
        weight_value=Decimal(oz),
        weight_unit="OZ_T",
        purity=Decimal("1.0"),
        quantity=qty,
        purchase_price=None if price is None else Decimal(price),
        melt_value_unit=Decimal(melt),
        market_value_unit=Decimal(market or melt),
        valuation_source="SPOT_MELT",
        **kw,
    )


def _slab(ws, market="1000.00", price="600.00"):
    return CollectionItem.objects.create(
        workspace=ws,
        title="Graded slab",
        category="SLAB",
        melt_value_unit=Decimal("0.00"),
        market_value_unit=Decimal(market),
        purchase_price=Decimal(price),
        valuation_source="PCGS",
    )


# ------------------------------------------------------------------ snapshots (1.1 / 1.2)


@pytest.mark.django_db
def test_snapshot_values_roll_up_retail_melt_premium_cost_and_metals(user_a):
    _, ws, _ = user_a
    _spots()
    _bullion(ws, "SILVER", oz="10", qty=2, price="500.00", melt="300.00", market="330.00")
    _bullion(ws, "GOLD", oz="1", price="2000.00", melt="2400.00")
    _slab(ws)
    CollectionItem.objects.create(
        workspace=ws, title="Sold", metal_type="SILVER", weight_value=Decimal("5"), weight_unit="OZ_T",
        purity=Decimal("1.0"), status="SOLD", market_value_unit=Decimal("999.00"),
        melt_value_unit=Decimal("999.00"), purchase_price=Decimal("1.00"),
    )

    snap = upsert_vault_snapshot(ws)

    assert snap.snapshot_date == utc_today()
    assert snap.total_market_value == Decimal("660.00") + Decimal("2400.00") + Decimal("1000.00")
    assert snap.total_melt_value == Decimal("600.00") + Decimal("2400.00")
    assert snap.total_cost_basis == Decimal("3100.00")
    # silver premium (660-600) + gold premium (0) + slab (non-metal: full market value)
    assert snap.numismatic_premium_value == Decimal("1060.00")
    assert snap.gsr == Decimal("80.00")
    assert snap.metal_oz_json == {"GOLD": "1.0000", "SILVER": "20.0000"}
    assert snap.metal_cost_json == {"GOLD": "2000.00", "SILVER": "500.00"}


@pytest.mark.django_db
def test_snapshot_upsert_is_idempotent_for_same_day(user_a):
    _, ws, _ = user_a
    _spots()
    item = _bullion(ws, price="100.00", melt="100.00")
    first = upsert_vault_snapshot(ws)
    item.market_value_unit = Decimal("150.00")
    item.save()
    second = upsert_vault_snapshot(ws)

    assert first.id == second.id
    assert VaultValuationSnapshot.objects.filter(workspace=ws).count() == 1
    assert second.total_market_value == Decimal("150.00")


@pytest.mark.django_db
def test_unique_constraint_on_workspace_and_date(user_a):
    _, ws, _ = user_a
    VaultValuationSnapshot.objects.create(workspace=ws, snapshot_date=utc_today())
    with pytest.raises(IntegrityError), transaction.atomic():
        VaultValuationSnapshot.objects.create(workspace=ws, snapshot_date=utc_today())


@pytest.mark.django_db
def test_daily_task_runs_twice_without_duplicates_and_isolates_vaults(user_a, user_b):
    _, ws_a, _ = user_a
    _, ws_b, _ = user_b
    _spots()
    _bullion(ws_a, price="100.00", melt="100.00")
    _bullion(ws_b, "GOLD", oz="1", price="2000.00", melt="2400.00")

    r1 = snapshot_vault_valuations_task()
    r2 = snapshot_vault_valuations_task()

    assert r1["snapshots"] == 2 and r2["snapshots"] == 2 and r2["failed"] == 0
    assert VaultValuationSnapshot.objects.count() == 2
    snap_a = VaultValuationSnapshot.objects.get(workspace=ws_a)
    snap_b = VaultValuationSnapshot.objects.get(workspace=ws_b)
    assert snap_a.total_market_value == Decimal("100.00")
    assert snap_b.total_market_value == Decimal("2400.00")
    assert snap_a.metal_oz_json == {"SILVER": "10.0000"}
    assert snap_b.metal_oz_json == {"GOLD": "1.0000"}


@pytest.mark.django_db
def test_snapshot_all_vaults_skips_empty_vaults_without_history(user_a, user_b):
    _, ws_a, _ = user_a
    _, ws_b, _ = user_b
    _spots()
    _bullion(ws_a)
    stats = snapshot_all_vaults()
    assert stats["snapshots"] == 1
    assert not VaultValuationSnapshot.objects.filter(workspace=ws_b).exists()


def test_beat_schedule_registers_daily_snapshot(settings):
    entry = settings.CELERY_BEAT_SCHEDULE["snapshot-vault-valuations-daily"]
    assert entry["task"] == "apps.valuation.tasks.snapshot_vault_valuations_task"


# ------------------------------------------------------------------ history API (2.1)


def _seed_history(ws, days):
    today = utc_today()
    for offset in days:
        VaultValuationSnapshot.objects.create(
            workspace=ws,
            snapshot_date=today - timedelta(days=offset),
            total_market_value=Decimal(1000 - offset),
            total_melt_value=Decimal(900 - offset),
            total_cost_basis=Decimal("800.00"),
            numismatic_premium_value=Decimal("100.00"),
        )


@pytest.mark.django_db
def test_history_requires_auth(api_client):
    assert api_client.get("/api/v1/valuation/history").status_code == 401


@pytest.mark.django_db
def test_history_default_1m_free_tier_seeds_today_and_filters_window(api_client, user_a):
    _, ws, token = user_a
    _spots()
    _bullion(ws, price="100.00", melt="100.00")
    _seed_history(ws, [5, 20, 45, 200])

    resp = api_client.get("/api/v1/valuation/history", **_h(token))
    assert resp.status_code == 200
    body = resp.json()
    assert body["range"] == "1M"
    dates = [p["date"] for p in body["points"]]
    assert len(dates) == 3  # 20d, 5d, and seeded today
    assert dates == sorted(dates)
    assert dates[-1] == utc_today().isoformat()
    assert body["points"][-1]["total_market_value"] == "100.00"
    assert body["weighted_avg_cost"][0]["metal_type"] == "SILVER"


@pytest.mark.django_db
def test_history_3m_free_allowed_but_1y_and_all_gated(api_client, user_a):
    _, ws, token = user_a
    _seed_history(ws, [1])
    assert api_client.get("/api/v1/valuation/history?range=3M", **_h(token)).status_code == 200
    for rng in ("1Y", "ALL"):
        resp = api_client.get(f"/api/v1/valuation/history?range={rng}", **_h(token))
        assert resp.status_code == 402
        assert resp.json()["code"] == "PLAN_LIMIT_REACHED"
        assert resp.json()["limit_type"] == "valuation_history"


@pytest.mark.django_db
def test_history_plus_tier_gets_1y_and_all(api_client, user_a):
    user, ws, token = user_a
    _upgrade(user)
    _seed_history(ws, [10, 100, 300, 500])
    one_year = api_client.get("/api/v1/valuation/history?range=1Y", **_h(token)).json()
    all_time = api_client.get("/api/v1/valuation/history?range=ALL", **_h(token)).json()
    assert one_year["raw_point_count"] == 4  # 10d, 100d, 300d + seeded today
    assert all_time["raw_point_count"] == 5


@pytest.mark.django_db
def test_history_not_gated_when_billing_not_enforced(api_client, user_a, settings):
    settings.BILLING_ENFORCE_TIERS = False
    _, _, token = user_a
    assert api_client.get("/api/v1/valuation/history?range=ALL", **_h(token)).status_code == 200


@pytest.mark.django_db
def test_history_rejects_unknown_range(api_client, user_a):
    _, _, token = user_a
    assert api_client.get("/api/v1/valuation/history?range=5Y", **_h(token)).status_code == 400


@pytest.mark.django_db
def test_history_is_isolated_per_vault(api_client, user_a, user_b):
    _, ws_a, token_a = user_a
    _, ws_b, _ = user_b
    _seed_history(ws_b, [3, 4])
    body = api_client.get("/api/v1/valuation/history", **_h(token_a)).json()
    assert body["raw_point_count"] == 1  # only Alice's seeded "today" point
    assert VaultValuationSnapshot.objects.filter(workspace=ws_a).count() == 1


@pytest.mark.django_db
def test_history_includes_cost_basis_baseline_before_tracking(api_client, user_a):
    user, ws, token = user_a
    _upgrade(user)
    _spots()
    today = utc_today()
    _bullion(ws, price="100.00", melt="100.00", purchase_date=today - timedelta(days=200))
    _bullion(ws, price="50.00", melt="50.00", purchase_date=today - timedelta(days=100))
    body = api_client.get("/api/v1/valuation/history?range=1Y", **_h(token)).json()
    baseline = [p for p in body["points"] if p["is_baseline"]]
    assert [p["total_cost_basis"] for p in baseline] == ["100.00", "150.00"]
    assert baseline[0]["total_market_value"] is None
    assert body["has_baseline"] is True
    assert body["points"][-1]["is_baseline"] is False


def _pts(n, start=None):
    start = start or utc_today() - timedelta(days=n)
    return [{"date": start + timedelta(days=i), "v": i, "is_baseline": False} for i in range(n)]


def test_downsample_daily_for_short_ranges():
    pts = _pts(90)
    assert len(downsample_points(pts, "1M")) == 90
    assert len(downsample_points(pts, "3M")) == 90


def test_downsample_1y_every_three_days_then_weekly():
    out = downsample_points(_pts(365), "1Y")
    assert len(out) <= 123
    assert out[-1]["v"] == 364  # latest point always retained
    assert len(downsample_points(_pts(360), "1Y")) <= 122


def test_downsample_all_weekly_then_monthly():
    weekly = downsample_points(_pts(700), "ALL")
    assert 95 <= len(weekly) <= 102
    monthly = downsample_points(_pts(2000), "ALL")
    assert len(monthly) <= 70
    assert monthly[-1]["v"] == 1999


# ------------------------------------------------------------------ weighted avg cost


@pytest.mark.django_db
def test_weighted_avg_cost_excludes_zero_cost_and_flags_partial_coverage(user_a):
    _, ws, _ = user_a
    _bullion(ws, "SILVER", oz="10", price="300.00")
    _bullion(ws, "SILVER", oz="10", price="100.00")
    _bullion(ws, "SILVER", oz="10", price="0.00")  # gifted: excluded from divisor
    _bullion(ws, "GOLD", oz="1", price="2000.00", melt="2400.00")
    rows = {r["metal_type"]: r for r in weighted_avg_cost_by_metal(ws)}
    assert rows["SILVER"]["avg_cost_per_troy_oz"] == Decimal("20.00")
    assert rows["SILVER"]["partial_coverage"] is True
    assert rows["SILVER"]["coverage_pct"] == Decimal("66.67")
    assert rows["SILVER"]["uncosted_items"] == 1
    assert rows["GOLD"]["avg_cost_per_troy_oz"] == Decimal("2000.00")
    assert rows["GOLD"]["partial_coverage"] is False


# ------------------------------------------------------------------ allocation math (2.2)


def test_validate_targets_requires_sum_100_and_known_buckets():
    ok = validate_allocation_targets({"gold": "60", "SILVER": 30, "PLATINUM": "5", "NUMISMATIC": "5"})
    assert ok["GOLD"] == Decimal("60.00") and sum(ok.values()) == Decimal("100")
    for bad in (
        {"GOLD": "50", "SILVER": "40"},
        {"GOLD": "100", "BITCOIN": "0"},
        {"GOLD": "-10", "SILVER": "110"},
        {},
    ):
        with pytest.raises(ValueError):
            validate_allocation_targets(bad)


def test_compute_drift_matches_spec_scenario():
    # 60% silver / 25% gold / 15% numismatic of $10,000 vs target 50 gold / 40 silver / 10 numismatic
    values = {
        "GOLD": Decimal("2500"), "SILVER": Decimal("6000"), "PLATINUM": Decimal("0"),
        "PALLADIUM": Decimal("0"), "COPPER": Decimal("0"), "NUMISMATIC": Decimal("1500"),
    }
    oz = {"GOLD": Decimal("1.0417"), "SILVER": Decimal("200"), "PLATINUM": Decimal("0"),
          "PALLADIUM": Decimal("0"), "COPPER": Decimal("0")}
    targets = {"GOLD": Decimal("50"), "SILVER": Decimal("40"), "NUMISMATIC": Decimal("10")}
    out = compute_allocation_drift(values, oz, targets, {"GOLD": Decimal("2400"), "SILVER": Decimal("30")})
    rows = {r["bucket"]: r for r in out["rows"]}

    assert out["total_value"] == Decimal("10000.00")
    assert rows["SILVER"]["current_pct"] == Decimal("60.00")
    assert rows["SILVER"]["drift_pct"] == Decimal("20.00")
    assert rows["SILVER"]["drift_value"] == Decimal("2000.00")
    assert rows["SILVER"]["drift_fine_troy_oz"] == Decimal("66.6667")
    assert rows["SILVER"]["action"] == "REDUCE"
    assert rows["GOLD"]["drift_pct"] == Decimal("-25.00")
    assert rows["GOLD"]["drift_value"] == Decimal("-2500.00")
    assert rows["GOLD"]["drift_fine_troy_oz"] == Decimal("-1.0417")
    assert rows["GOLD"]["action"] == "ADD"
    assert rows["NUMISMATIC"]["drift_fine_troy_oz"] is None
    assert rows["NUMISMATIC"]["action"] == "ADD" or rows["NUMISMATIC"]["action"] == "REDUCE"
    assert rows["PLATINUM"]["action"] == "HOLD"


def test_compute_drift_empty_vault_and_no_targets():
    zero = {b: Decimal("0") for b in ("GOLD", "SILVER", "PLATINUM", "PALLADIUM", "COPPER", "NUMISMATIC")}
    out = compute_allocation_drift(zero, {}, {}, {})
    assert out["total_value"] == Decimal("0.00") and out["has_targets"] is False
    assert all(r["action"] == "HOLD" for r in out["rows"])


def test_silver_to_gold_swap_math_with_three_percent_spreads():
    r = simulate_gsr_swap(
        from_metal="SILVER", to_metal="GOLD", oz_to_swap=Decimal("500"),
        from_spot=Decimal("30"), to_spot=Decimal("2400"),
        dealer_buy_spread_pct=Decimal("3"), dealer_sell_spread_pct=Decimal("3"),
    )
    assert r["proceeds_usd"] == Decimal("14550.00")  # 500 * 30 * 0.97
    assert r["ideal_to_oz"] == Decimal("6.2500")  # 500 / GSR(80)
    assert r["net_to_oz"] == Decimal("5.8859")  # 14550 / (2400 * 1.03)
    assert r["spread_loss_to_oz"] == Decimal("0.3641")
    assert r["current_gsr"] == Decimal("80.00")
    # round trip must rise by ((1.03)/(0.97))^2
    assert r["breakeven_gsr"] == Decimal("90.20")
    assert r["breakeven_gsr_direction"] == "AT_OR_ABOVE"


def test_gold_to_silver_swap_breakeven_gsr_must_fall():
    r = simulate_gsr_swap(
        from_metal="GOLD", to_metal="SILVER", oz_to_swap=Decimal("1"),
        from_spot=Decimal("2400"), to_spot=Decimal("30"),
        dealer_buy_spread_pct=Decimal("3"), dealer_sell_spread_pct=Decimal("3"),
    )
    assert r["current_gsr"] == Decimal("80.00")
    assert r["breakeven_gsr"] == Decimal("70.95")
    assert r["breakeven_gsr_direction"] == "AT_OR_BELOW"
    assert r["net_to_oz"] < r["ideal_to_oz"]


def test_zero_spread_swap_has_no_loss_and_breakeven_equals_current():
    r = simulate_gsr_swap(
        from_metal="SILVER", to_metal="GOLD", oz_to_swap=Decimal("80"),
        from_spot=Decimal("30"), to_spot=Decimal("2400"),
        dealer_buy_spread_pct=Decimal("0"), dealer_sell_spread_pct=Decimal("0"),
    )
    assert r["net_to_oz"] == r["ideal_to_oz"] == Decimal("1.0000")
    assert r["spread_loss_usd"] == Decimal("0.00")
    assert r["breakeven_gsr"] == Decimal("80.00")


def test_non_gold_silver_swap_has_no_gsr_breakeven():
    r = simulate_gsr_swap(
        from_metal="SILVER", to_metal="PLATINUM", oz_to_swap=Decimal("100"),
        from_spot=Decimal("30"), to_spot=Decimal("1000"),
        dealer_buy_spread_pct=Decimal("2"), dealer_sell_spread_pct=Decimal("2"),
    )
    assert r["breakeven_gsr"] is None and r["current_gsr"] is None
    assert r["breakeven_price_ratio"] > Decimal("33.33")


# ------------------------------------------------------------------ allocation API (2.2)


def _put(client, token, body, ws=None):
    return client.put(
        "/api/v1/valuation/allocation-targets",
        data=json.dumps(body),
        content_type="application/json",
        **_h(token, ws),
    )


def _post_swap(client, token, body):
    return client.post(
        "/api/v1/valuation/gsr-swap-simulate",
        data=json.dumps(body),
        content_type="application/json",
        **_h(token),
    )


@pytest.mark.django_db
def test_allocation_planner_endpoints_gated_for_free_tier(api_client, user_a):
    _, _, token = user_a
    assert api_client.get("/api/v1/valuation/allocation-targets", **_h(token)).status_code == 402
    assert _put(api_client, token, {"targets": {"GOLD": "100"}}).status_code == 402
    resp = _post_swap(api_client, token, {"oz_to_swap": "10"})
    assert resp.status_code == 402
    assert resp.json()["limit_type"] == "allocation_planner"


@pytest.mark.django_db
def test_allocation_targets_put_get_roundtrip_with_drift(api_client, user_a):
    user, ws, token = user_a
    _upgrade(user)
    _spots()
    _bullion(ws, "SILVER", oz="100", price="2500.00", melt="3000.00")
    _bullion(ws, "GOLD", oz="1", price="2000.00", melt="2400.00")

    empty = api_client.get("/api/v1/valuation/allocation-targets", **_h(token)).json()
    assert empty["has_targets"] is False

    resp = _put(api_client, token, {"targets": {"GOLD": "50", "SILVER": "50"}})
    assert resp.status_code == 200
    body = api_client.get("/api/v1/valuation/allocation-targets", **_h(token)).json()
    assert body["has_targets"] is True
    assert body["targets"]["GOLD"] == "50.00"
    rows = {r["bucket"]: r for r in body["rows"]}
    assert rows["SILVER"]["current_pct"] == "55.56"
    assert rows["SILVER"]["action"] == "REDUCE"
    assert rows["GOLD"]["action"] == "ADD"
    assert VaultAllocationTarget.objects.filter(workspace=ws).count() == 1

    # second PUT updates the same row
    assert _put(api_client, token, {"targets": {"GOLD": "40", "SILVER": "60"}}).status_code == 200
    assert VaultAllocationTarget.objects.filter(workspace=ws).count() == 1


@pytest.mark.django_db
def test_allocation_targets_put_validation_errors(api_client, user_a):
    user, _, token = user_a
    _upgrade(user)
    assert _put(api_client, token, {"targets": {"GOLD": "50", "SILVER": "40"}}).status_code == 400
    assert _put(api_client, token, {"targets": {"BITCOIN": "100"}}).status_code == 400
    assert _put(api_client, token, {"targets": {}}).status_code == 400


@pytest.mark.django_db
def test_allocation_targets_viewer_cannot_write_and_vaults_isolated(
    api_client, user_a, user_b, viewer_user
):
    owner, ws, token = user_a
    _upgrade(owner)
    viewer, _, viewer_token = viewer_user
    _upgrade(viewer)
    assert _put(api_client, viewer_token, {"targets": {"GOLD": "100"}}, ws=ws.id).status_code == 403
    assert _put(api_client, token, {"targets": {"GOLD": "100"}}).status_code == 200

    other, _, other_token = user_b
    _upgrade(other)
    other_body = api_client.get("/api/v1/valuation/allocation-targets", **_h(other_token)).json()
    assert other_body["has_targets"] is False


@pytest.mark.django_db
def test_gsr_swap_endpoint_math_validation_and_holdings(api_client, user_a):
    user, ws, token = user_a
    _upgrade(user)
    _spots()
    _bullion(ws, "SILVER", oz="100", price="2500.00", melt="3000.00")

    resp = _post_swap(api_client, token, {"oz_to_swap": "50", "dealer_buy_spread_pct": "3", "dealer_sell_spread_pct": "3"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["from_metal"] == "SILVER" and body["to_metal"] == "GOLD"
    assert body["net_to_oz"] == "0.5886"
    assert body["exceeds_holdings"] is False and body["held_fine_troy_oz"] == "100.0000"

    assert _post_swap(api_client, token, {"oz_to_swap": "500"}).json()["exceeds_holdings"] is True
    assert _post_swap(api_client, token, {"oz_to_swap": "0"}).status_code == 400
    assert _post_swap(api_client, token, {"oz_to_swap": "5", "to_metal": "SILVER"}).status_code == 400
    assert _post_swap(api_client, token, {"oz_to_swap": "5", "to_metal": "NUMISMATIC"}).status_code == 400
    assert _post_swap(api_client, token, {"oz_to_swap": "5", "dealer_buy_spread_pct": "75"}).status_code == 400


@pytest.mark.django_db
def test_gsr_swap_without_spots_returns_409(api_client, user_a):
    user, _, token = user_a
    _upgrade(user)
    assert _post_swap(api_client, token, {"oz_to_swap": "5"}).status_code == 409


@pytest.mark.django_db
def test_snapshot_refresh_window_reuses_fresh_row(user_a):
    from apps.valuation.analytics import ensure_current_snapshot

    _, ws, _ = user_a
    _spots()
    item = _bullion(ws, price="100.00", melt="100.00")
    first = ensure_current_snapshot(ws)
    item.market_value_unit = Decimal("500.00")
    item.save()
    assert ensure_current_snapshot(ws).total_market_value == Decimal("100.00")  # fresh: not recomputed
    VaultValuationSnapshot.objects.filter(pk=first.pk).update(updated_at=timezone.now() - timedelta(hours=2))
    assert ensure_current_snapshot(ws).total_market_value == Decimal("500.00")
