"""IRC §408(m) collectibles holding-period and estimated-tax math (informational only)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

LONG_TERM_THRESHOLD_DAYS = 365
COLLECTIBLES_RATE_CAP = Decimal("0.28")
NIIT_RATE = Decimal("0.038")
DEFAULT_MARGINAL_RATE = Decimal("0.24")
TAX_DISCLAIMER = (
    "Estimates are informational only and not legal, tax, or CPA advice. Collectibles (IRC §408(m)) "
    "held more than one year are taxed at your ordinary rate up to a 28% cap; shorter holds are taxed "
    "as ordinary income; a 3.8% NIIT may apply. Verify all figures with a qualified tax professional."
)

TERM_SHORT = "SHORT"
TERM_LONG = "LONG"
TERM_UNKNOWN = "UNKNOWN_TERM"
TERM_UNKNOWN_LABEL = "UNKNOWN_TERM (Verify Date)"

_CENT = Decimal("0.01")


def money(value: Decimal | int | float | str) -> Decimal:
    return Decimal(value).quantize(_CENT, rounding=ROUND_HALF_UP)


def holding_days(acquired: date | None, disposed: date) -> int | None:
    if acquired is None:
        return None
    return (disposed - acquired).days


def classify_term(acquired: date | None, disposed: date) -> str:
    """`> 365 days` is Long-Term, `<= 365 days` Short-Term, undated lots are `UNKNOWN_TERM`."""
    days = holding_days(acquired, disposed)
    if days is None:
        return TERM_UNKNOWN
    return TERM_LONG if days > LONG_TERM_THRESHOLD_DAYS else TERM_SHORT


def term_label(term: str) -> str:
    if term == TERM_LONG:
        return "Long"
    if term == TERM_SHORT:
        return "Short"
    return TERM_UNKNOWN_LABEL


def applicable_rate(term: str, marginal_rate: Decimal) -> Decimal:
    """Long-term collectibles are capped at 28%; short-term (and unknown, conservatively) use ordinary."""
    if term == TERM_LONG:
        return min(marginal_rate, COLLECTIBLES_RATE_CAP)
    return marginal_rate


@dataclass(frozen=True)
class TaxEstimate:
    income_tax: Decimal
    niit: Decimal

    @property
    def total(self) -> Decimal:
        return self.income_tax + self.niit


def estimate_tax(gain: Decimal, term: str, marginal_rate: Decimal, *, niit_enabled: bool) -> TaxEstimate:
    """Estimated tax for one net gain figure. Losses produce no tax."""
    if gain <= 0:
        return TaxEstimate(Decimal("0.00"), Decimal("0.00"))
    income_tax = money(gain * applicable_rate(term, marginal_rate))
    niit = money(gain * NIIT_RATE) if niit_enabled else Decimal("0.00")
    return TaxEstimate(income_tax, niit)


def estimate_year_tax(
    *,
    short_gain: Decimal,
    long_gain: Decimal,
    marginal_rate: Decimal,
    niit_enabled: bool,
) -> dict[str, Decimal]:
    """Net short vs. long-term results (loss in one bucket offsets gain in the other), then estimate."""
    taxable_short = max(short_gain, Decimal("0"))
    taxable_long = max(long_gain, Decimal("0"))
    if short_gain < 0 < long_gain:
        taxable_short, taxable_long = Decimal("0"), max(long_gain + short_gain, Decimal("0"))
    elif long_gain < 0 < short_gain:
        taxable_long, taxable_short = Decimal("0"), max(short_gain + long_gain, Decimal("0"))
    short_est = estimate_tax(taxable_short, TERM_SHORT, marginal_rate, niit_enabled=niit_enabled)
    long_est = estimate_tax(taxable_long, TERM_LONG, marginal_rate, niit_enabled=niit_enabled)
    return {
        "taxable_short_gain": money(taxable_short),
        "taxable_long_gain": money(taxable_long),
        "short_term_tax": short_est.income_tax,
        "long_term_tax": long_est.income_tax,
        "niit": short_est.niit + long_est.niit,
        "total": short_est.total + long_est.total,
    }
