"""Background alert evaluation after each spot refresh (edge detection + cooldown)."""

from __future__ import annotations

import logging
from datetime import timedelta
from decimal import Decimal

from django.db.models import F, Sum
from django.utils import timezone

from apps.accounts.models import PlanTier, get_user_entitlement_status
from apps.catalog.models import CollectionItem
from apps.valuation.fx import get_fx_rate

from .dispatchers import DISPATCHERS, build_alert_message, send_expo_push_for_user
from .models import AlertDeliveryLog, AlertRule

logger = logging.getLogger(__name__)

SPOT_METRIC_TO_METAL = {
    "SPOT_XAU": "GOLD",
    "SPOT_XAG": "SILVER",
    "SPOT_XPT": "PLATINUM",
    "SPOT_XPD": "PALLADIUM",
    "SPOT_XCU": "COPPER",
}


def _gsr(spots: dict[str, Decimal] | None) -> Decimal | None:
    if not spots:
        return None
    gold, silver = spots.get("GOLD"), spots.get("SILVER")
    if gold and silver and silver > 0:
        return (gold / silver).quantize(Decimal("0.01"))
    return None


def metric_value_usd(metric: str, spots: dict[str, Decimal] | None) -> Decimal | None:
    """Spot or GSR value from a spot map (USD/ozt); None when unavailable."""
    if metric == "GSR":
        return _gsr(spots)
    metal = SPOT_METRIC_TO_METAL.get(metric)
    if metal and spots:
        return spots.get(metal)
    return None


def portfolio_value_usd(workspace_id) -> Decimal:
    total = (
        CollectionItem.objects.filter(workspace_id=workspace_id)
        .exclude(status=CollectionItem.Status.SOLD)
        .aggregate(total=Sum(F("market_value_unit") * F("quantity")))["total"]
    )
    return Decimal(total or 0)


def condition_met(
    operator: str, threshold: Decimal, current: Decimal, previous: Decimal | None
) -> bool:
    if operator == AlertRule.Operator.GT:
        return current > threshold
    if operator == AlertRule.Operator.LT:
        return current < threshold
    if previous is None:
        return False
    if operator == AlertRule.Operator.CROSSES_ABOVE:
        return previous <= threshold < current
    if operator == AlertRule.Operator.CROSSES_BELOW:
        return previous >= threshold > current
    return False


def in_cooldown(rule: AlertRule, now) -> bool:
    if rule.last_triggered_at is None:
        return False
    return now < rule.last_triggered_at + timedelta(minutes=rule.cooldown_minutes)


def _to_display(metric: str, value_usd: Decimal, currency: str) -> Decimal:
    if metric == "GSR":
        return value_usd
    return (value_usd * get_fx_rate(currency)).quantize(Decimal("0.0001"))


def _effective_channels(rule: AlertRule) -> list[str]:
    ent = get_user_entitlement_status(rule.user)
    free = bool(ent["enforce_tiers"]) and ent["tier"] == PlanTier.FREE
    channels = [c for c in (rule.channels or []) if c in DISPATCHERS]
    if free:
        channels = [c for c in channels if c != AlertRule.Channel.WEBHOOK]
    return channels


def fire_rule(rule: AlertRule, value: Decimal) -> None:
    message = build_alert_message(rule, value)
    channels = _effective_channels(rule)
    requested = [c for c in (rule.channels or []) if c in DISPATCHERS]
    for channel in requested:
        if channel not in channels:
            AlertDeliveryLog.objects.create(
                rule=rule,
                channel=channel,
                status=AlertDeliveryLog.Status.SKIPPED,
                detail="Channel not available on current plan.",
                observed_value=value,
            )
            continue
        try:
            DISPATCHERS[channel](rule, value, message)
        except Exception as exc:
            logger.exception("Alert dispatch crashed for rule %s channel %s", rule.id, channel)
            AlertDeliveryLog.objects.create(
                rule=rule,
                channel=channel,
                status=AlertDeliveryLog.Status.FAILED,
                detail=f"Dispatcher error: {exc}"[:500],
                observed_value=value,
            )
    send_expo_push_for_user(
        rule.user_id,
        title=message["title"],
        body=message["body"],
        data={"rule_id": str(rule.id), "route": "/alerts"},
    )


def evaluate_alert_rules(
    previous_spots: dict[str, Decimal] | None,
    current_spots: dict[str, Decimal] | None,
    *,
    now=None,
) -> dict[str, int]:
    """Evaluate all active rules against the latest spot map.

    `previous_spots` is the spot map prior to the refresh (prior `SpotPriceSnapshot` set); it drives
    `CROSSES_*` edge detection for spot/GSR rules. Portfolio rules use the rule's `last_value`.
    """
    now = now or timezone.now()
    stats = {"evaluated": 0, "triggered": 0, "suppressed": 0}
    portfolio_cache: dict = {}
    rules = AlertRule.objects.filter(is_active=True).select_related("user", "workspace")
    for rule in rules.iterator(chunk_size=200):
        try:
            if rule.metric == AlertRule.Metric.PORTFOLIO_VALUE:
                usd = portfolio_cache.get(rule.workspace_id)
                if usd is None:
                    usd = portfolio_cache[rule.workspace_id] = portfolio_value_usd(rule.workspace_id)
                current = _to_display(rule.metric, usd, rule.currency)
                previous = rule.last_value
            else:
                usd = metric_value_usd(rule.metric, current_spots)
                if usd is None:
                    continue
                current = _to_display(rule.metric, usd, rule.currency)
                prev_usd = metric_value_usd(rule.metric, previous_spots)
                previous = (
                    _to_display(rule.metric, prev_usd, rule.currency)
                    if prev_usd is not None
                    else rule.last_value
                )
            stats["evaluated"] += 1
            met = condition_met(rule.operator, rule.threshold, current, previous)
            update_fields = ["last_value"]
            rule.last_value = current
            if met:
                if in_cooldown(rule, now):
                    stats["suppressed"] += 1
                else:
                    rule.last_triggered_at = now
                    update_fields.append("last_triggered_at")
                    # Persist the trigger before dispatching so retries never double-send.
                    rule.save(update_fields=update_fields)
                    fire_rule(rule, current)
                    stats["triggered"] += 1
                    continue
            rule.save(update_fields=update_fields)
        except Exception:
            logger.exception("Alert rule %s evaluation failed", rule.id)
    return stats
