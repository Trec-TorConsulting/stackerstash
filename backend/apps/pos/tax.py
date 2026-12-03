"""POS sales-tax engine (mirror: `frontend/src/lib/posTax.ts`). Pure integer-cent math, no I/O.

Semantics per line class:

* `BULLION` is taxable iff the rule `applies_to_bullion`, the state is not fully exempt and the
  vault's qualifying bullion subtotal is *below* `min_threshold_usd` (a threshold of 0 means none).
* `NUMISMATIC` / `CURRENCY` follow `applies_to_numismatics` / `applies_to_currency`.
* `OTHER` (cards, accessories) is always taxable unless the state is fully exempt.
* A valid resale certificate for the sale state exempts everything.
* The trade-in credit reduces the taxable base proportionally across the taxable lines.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from apps.catalog.models import CollectionItem

BULLION = "BULLION"
NUMISMATIC = "NUMISMATIC"
CURRENCY = "CURRENCY"
OTHER = "OTHER"
TAX_CLASSES = (BULLION, NUMISMATIC, CURRENCY, OTHER)

RULE_FIELDS = (
    "is_fully_exempt",
    "min_threshold_usd",
    "applies_to_bullion",
    "applies_to_numismatics",
    "applies_to_currency",
)


def to_cents(value: Any) -> int:
    return int((Decimal(str(value)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def cents_to_decimal(cents: int) -> Decimal:
    return (Decimal(cents) / 100).quantize(Decimal("0.01"))


def classify_item(item: CollectionItem) -> str:
    """Derive the tax class of a catalog item."""
    cat = item.category
    if cat == CollectionItem.Category.PAPER:
        return CURRENCY
    if cat in (CollectionItem.Category.BAR, CollectionItem.Category.ROUND):
        return BULLION
    if (
        item.metal_type != CollectionItem.MetalType.NONE
        and item.collectibility_tier == CollectionItem.CollectibilityTier.BULLION
    ):
        return BULLION
    if cat in (CollectionItem.Category.CARD, CollectionItem.Category.OTHER):
        return OTHER
    return NUMISMATIC


def effective_rule(rule: Any, overrides: dict | None = None) -> dict[str, Any]:
    """Merge a `StateBullionTaxRule` (or dict) with a vault's per-state override dict."""
    base = {f: (rule[f] if isinstance(rule, dict) else getattr(rule, f)) for f in RULE_FIELDS}
    for key, val in (overrides or {}).items():
        if key in RULE_FIELDS and val is not None:
            base[key] = val
    base["min_threshold_usd"] = Decimal(str(base["min_threshold_usd"]))
    return base


@dataclass
class TaxResult:
    taxable_cents: int
    tax_cents: int
    rate: Decimal
    exempt_reason: str
    bullion_subtotal_cents: int
    class_taxable: dict[str, bool]

    def as_dict(self) -> dict[str, Any]:
        return {
            "taxable_amount": str(cents_to_decimal(self.taxable_cents)),
            "tax_amount": str(cents_to_decimal(self.tax_cents)),
            "rate": str(self.rate),
            "exempt_reason": self.exempt_reason,
            "bullion_subtotal": str(cents_to_decimal(self.bullion_subtotal_cents)),
            "class_taxable": self.class_taxable,
        }


def compute_tax(
    lines: list[dict[str, Any]],
    *,
    rule: dict[str, Any] | None,
    local_rate_pct: Decimal | float | str,
    trade_in_credit: Decimal | float | str = 0,
    resale_exempt: bool = False,
) -> TaxResult:
    """`lines`: `[{"tax_class": str, "amount": number}]` (line totals). `local_rate_pct` e.g. `8.25`."""
    rate = Decimal(str(local_rate_pct))
    totals = {c: 0 for c in TAX_CLASSES}
    for ln in lines:
        cls = ln.get("tax_class") if ln.get("tax_class") in TAX_CLASSES else NUMISMATIC
        totals[cls] += to_cents(ln["amount"])
    subtotal = sum(totals.values())
    bullion_sub = totals[BULLION]

    exempt_reason = ""
    taxable_class = {c: True for c in TAX_CLASSES}
    if resale_exempt:
        exempt_reason = "RESALE_CERTIFICATE"
        taxable_class = {c: False for c in TAX_CLASSES}
    elif rule is not None:
        if rule["is_fully_exempt"]:
            exempt_reason = "NO_STATE_SALES_TAX"
            taxable_class = {c: False for c in TAX_CLASSES}
        else:
            threshold = to_cents(rule["min_threshold_usd"])
            bullion_ok = rule["applies_to_bullion"] and not (threshold > 0 and bullion_sub >= threshold)
            taxable_class[BULLION] = bool(bullion_ok)
            taxable_class[NUMISMATIC] = bool(rule["applies_to_numismatics"])
            taxable_class[CURRENCY] = bool(rule["applies_to_currency"])
            if bullion_sub > 0 and not bullion_ok:
                exempt_reason = "BULLION_THRESHOLD" if rule["applies_to_bullion"] else "BULLION_EXEMPT"

    taxable = sum(totals[c] for c in TAX_CLASSES if taxable_class[c])
    credit = to_cents(trade_in_credit)
    if taxable and subtotal and credit:
        taxable = max(0, taxable - int((Decimal(credit) * taxable / subtotal).quantize(Decimal("1"), ROUND_HALF_UP)))
    tax = int((Decimal(taxable) * rate / 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return TaxResult(taxable, tax, rate, exempt_reason, bullion_sub, taxable_class)
