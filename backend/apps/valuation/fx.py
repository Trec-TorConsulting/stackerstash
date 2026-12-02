"""FX rate fetching, Redis caching (60m), and last-known-rate fallback."""

from __future__ import annotations

import logging
from datetime import datetime
from decimal import Decimal
from typing import Any

import httpx
from django.core.cache import cache
from django.utils import timezone

from .models import FxRateSnapshot
from .valuation_math import SUPPORTED_CURRENCIES, normalize_currency

logger = logging.getLogger(__name__)

FRANKFURTER_URL = "https://api.frankfurter.app/latest"
FX_CACHE_KEY = "valuation:fx_rates:USD"
FX_CACHE_TTL_SECONDS = 60 * 60

# Deterministic last-resort rates (per 1 USD) used only when no snapshot has ever been stored.
STATIC_FALLBACK_RATES: dict[str, Decimal] = {
    "USD": Decimal("1"),
    "CAD": Decimal("1.36"),
    "EUR": Decimal("0.92"),
    "GBP": Decimal("0.79"),
    "AUD": Decimal("1.52"),
    "CHF": Decimal("0.89"),
    "JPY": Decimal("155.00"),
    "SGD": Decimal("1.34"),
    "MXN": Decimal("17.50"),
    "NZD": Decimal("1.65"),
    "HKD": Decimal("7.80"),
    "NOK": Decimal("10.80"),
    "SEK": Decimal("10.60"),
    "INR": Decimal("83.50"),
    "ZAR": Decimal("18.50"),
}


def fetch_fx_rates_from_frankfurter(timeout: float = 8.0) -> dict[str, Decimal]:
    """Fetch USD->quote rates for all supported currencies from Frankfurter (ECB)."""
    quotes = [c for c in SUPPORTED_CURRENCIES if c != "USD"]
    with httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False) as client:
        resp = client.get(FRANKFURTER_URL, params={"from": "USD", "to": ",".join(quotes)})
        resp.raise_for_status()
        data = resp.json()
    raw = data.get("rates") or {}
    rates: dict[str, Decimal] = {"USD": Decimal("1")}
    for cur in quotes:
        value = raw.get(cur)
        if value is None:
            continue
        rate = Decimal(str(value))
        if rate > 0:
            rates[cur] = rate
    return rates


def refresh_fx_rates() -> dict[str, Any]:
    """Fetch fresh FX rates, persist snapshots, and prime the Redis cache.

    On any failure the previously cached/persisted rates remain authoritative.
    """
    try:
        rates = fetch_fx_rates_from_frankfurter()
    except Exception as exc:
        logger.warning("FX fetch failed; keeping last-known rates: %s", exc)
        return {"updated": 0, "stale": True}
    stored = {cur: r for cur, r in rates.items() if cur != "USD"}
    if not stored:
        return {"updated": 0, "stale": True}
    FxRateSnapshot.objects.bulk_create(
        [FxRateSnapshot(base="USD", quote=cur, rate=r) for cur, r in stored.items()]
    )
    payload = _build_payload(rates, fetched_at=timezone.now(), source="frankfurter.app", stale=False)
    cache.set(FX_CACHE_KEY, payload, timeout=FX_CACHE_TTL_SECONDS)
    return {"updated": len(stored), "stale": False}


def _build_payload(
    rates: dict[str, Decimal], *, fetched_at: datetime | None, source: str, stale: bool
) -> dict[str, Any]:
    return {
        "base": "USD",
        "rates": {k: str(v) for k, v in rates.items()},
        "fetched_at": fetched_at.isoformat() if fetched_at else None,
        "source": source,
        "stale": stale,
    }


def _load_last_known_from_db() -> dict[str, Any] | None:
    rates: dict[str, Decimal] = {"USD": Decimal("1")}
    newest: datetime | None = None
    for cur in SUPPORTED_CURRENCIES:
        if cur == "USD":
            continue
        snap = FxRateSnapshot.objects.filter(base="USD", quote=cur).first()
        if snap is None:
            continue
        rates[cur] = snap.rate
        if newest is None or snap.fetched_at > newest:
            newest = snap.fetched_at
    if len(rates) == 1:
        return None
    for cur, fallback in STATIC_FALLBACK_RATES.items():
        rates.setdefault(cur, fallback)
    return _build_payload(rates, fetched_at=newest, source="last-known", stale=True)


def get_fx_payload() -> dict[str, Any]:
    """Return `{base, rates, fetched_at, source, stale}` using Redis -> DB -> static fallback."""
    cached = cache.get(FX_CACHE_KEY)
    if cached:
        return cached
    payload = _load_last_known_from_db()
    if payload is None:
        payload = _build_payload(
            dict(STATIC_FALLBACK_RATES), fetched_at=None, source="static-fallback", stale=True
        )
    cache.set(FX_CACHE_KEY, payload, timeout=FX_CACHE_TTL_SECONDS)
    return payload


def get_fx_rates() -> dict[str, Decimal]:
    payload = get_fx_payload()
    return {k: Decimal(str(v)) for k, v in payload["rates"].items()}


def get_fx_rate(currency: str | None) -> Decimal:
    """USD->`currency` multiplier (1 for USD or unknown currencies)."""
    cur = normalize_currency(currency)
    if cur == "USD":
        return Decimal("1")
    return get_fx_rates().get(cur) or STATIC_FALLBACK_RATES.get(cur, Decimal("1"))
