"""Default US state bullion / numismatic / currency sales-tax rules (starting point; admin-editable).

Rows are `(code, name, mode, threshold_usd, note)`:

* `NONE`  - no state sales tax (`is_fully_exempt`); local taxes can still be entered per shop.
* `EXEMPT` - bullion and legal-tender coin/currency are exempt; numismatic collectibles are taxable.
* `THRESH` - bullion/currency are exempt once the qualifying subtotal meets `threshold_usd`.
* `TAXED`  - bullion is taxed like any other tangible goods.

These defaults reflect common dealer guidance and change often. Dealers SHOULD verify with their state
revenue department; Global Admins can edit the rows and each vault can override them per state.
"""

from __future__ import annotations

from decimal import Decimal

STATE_RULE_ROWS: list[tuple[str, str, str, int, str]] = [
    ("AL", "Alabama", "EXEMPT", 0, ""),
    ("AK", "Alaska", "NONE", 0, "No state sales tax; enter local rate."),
    ("AZ", "Arizona", "EXEMPT", 0, ""),
    ("AR", "Arkansas", "EXEMPT", 0, ""),
    ("CA", "California", "THRESH", 2000, "Bullion exempt at $2,000+ per sale."),
    ("CO", "Colorado", "EXEMPT", 0, ""),
    ("CT", "Connecticut", "EXEMPT", 0, ""),
    ("DE", "Delaware", "NONE", 0, "No sales tax."),
    ("DC", "District of Columbia", "EXEMPT", 0, ""),
    ("FL", "Florida", "THRESH", 500, "Bullion exempt at $500+ per sale."),
    ("GA", "Georgia", "EXEMPT", 0, ""),
    ("HI", "Hawaii", "TAXED", 0, "General excise tax applies."),
    ("ID", "Idaho", "EXEMPT", 0, ""),
    ("IL", "Illinois", "TAXED", 0, ""),
    ("IN", "Indiana", "EXEMPT", 0, ""),
    ("IA", "Iowa", "EXEMPT", 0, ""),
    ("KS", "Kansas", "EXEMPT", 0, ""),
    ("KY", "Kentucky", "EXEMPT", 0, ""),
    ("LA", "Louisiana", "EXEMPT", 0, ""),
    ("ME", "Maine", "EXEMPT", 0, ""),
    ("MD", "Maryland", "EXEMPT", 0, ""),
    ("MA", "Massachusetts", "THRESH", 1000, "Bullion exempt at $1,000+ per sale."),
    ("MI", "Michigan", "EXEMPT", 0, ""),
    ("MN", "Minnesota", "TAXED", 0, ""),
    ("MS", "Mississippi", "EXEMPT", 0, ""),
    ("MO", "Missouri", "EXEMPT", 0, ""),
    ("MT", "Montana", "NONE", 0, "No sales tax."),
    ("NE", "Nebraska", "EXEMPT", 0, ""),
    ("NV", "Nevada", "EXEMPT", 0, ""),
    ("NH", "New Hampshire", "NONE", 0, "No sales tax."),
    ("NJ", "New Jersey", "EXEMPT", 0, ""),
    ("NM", "New Mexico", "EXEMPT", 0, ""),
    ("NY", "New York", "THRESH", 1000, "Bullion exempt at $1,000+ per sale."),
    ("NC", "North Carolina", "EXEMPT", 0, ""),
    ("ND", "North Dakota", "EXEMPT", 0, ""),
    ("OH", "Ohio", "EXEMPT", 0, ""),
    ("OK", "Oklahoma", "EXEMPT", 0, ""),
    ("OR", "Oregon", "NONE", 0, "No sales tax."),
    ("PA", "Pennsylvania", "EXEMPT", 0, ""),
    ("RI", "Rhode Island", "TAXED", 0, ""),
    ("SC", "South Carolina", "EXEMPT", 0, ""),
    ("SD", "South Dakota", "EXEMPT", 0, ""),
    ("TN", "Tennessee", "EXEMPT", 0, ""),
    ("TX", "Texas", "EXEMPT", 0, ""),
    ("UT", "Utah", "EXEMPT", 0, ""),
    ("VT", "Vermont", "TAXED", 0, ""),
    ("VA", "Virginia", "EXEMPT", 0, ""),
    ("WA", "Washington", "EXEMPT", 0, ""),
    ("WV", "West Virginia", "EXEMPT", 0, ""),
    ("WI", "Wisconsin", "EXEMPT", 0, ""),
    ("WY", "Wyoming", "EXEMPT", 0, ""),
]

US_STATE_CODES = frozenset(row[0] for row in STATE_RULE_ROWS)


def rule_defaults(mode: str, threshold: int) -> dict:
    """Map a seed mode to `StateBullionTaxRule` field values."""
    if mode == "NONE":
        return {
            "is_fully_exempt": True,
            "min_threshold_usd": Decimal("0"),
            "applies_to_bullion": False,
            "applies_to_numismatics": False,
            "applies_to_currency": False,
        }
    if mode == "EXEMPT":
        return {
            "is_fully_exempt": False,
            "min_threshold_usd": Decimal("0"),
            "applies_to_bullion": False,
            "applies_to_numismatics": True,
            "applies_to_currency": False,
        }
    if mode == "THRESH":
        return {
            "is_fully_exempt": False,
            "min_threshold_usd": Decimal(threshold),
            "applies_to_bullion": True,
            "applies_to_numismatics": True,
            "applies_to_currency": True,
        }
    return {
        "is_fully_exempt": False,
        "min_threshold_usd": Decimal("0"),
        "applies_to_bullion": True,
        "applies_to_numismatics": True,
        "applies_to_currency": True,
    }


def seed_state_rules(model=None) -> int:
    """Idempotently insert missing state rows (never overwrites admin edits). Returns rows created."""
    if model is None:
        from .models import StateBullionTaxRule as model  # noqa: N813
    created = 0
    for code, name, mode, threshold, note in STATE_RULE_ROWS:
        _, was_created = model.objects.get_or_create(
            state_code=code,
            defaults={"state_name": name, "notes": note, **rule_defaults(mode, threshold)},
        )
        created += int(was_created)
    return created
