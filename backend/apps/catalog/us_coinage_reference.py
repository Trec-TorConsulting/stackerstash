"""US coinage reference: mint facilities, issue validity, 2026 schedule, and intake parsing."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

# Operating years verified from U.S. Mint facility histories (31 U.S.C. 5112 / Mint reports).
US_MINT_FACILITIES: tuple[dict[str, Any], ...] = (
    {"mint_code": "P", "name": "Philadelphia Mint", "city": "Philadelphia", "year_start": 1793, "year_end": None, "unmarked_periods": "1793-1979 (most denominations)"},
    {"mint_code": "O", "name": "New Orleans Mint", "city": "New Orleans", "year_start": 1838, "year_end": 1909, "unmarked_periods": ""},
    {"mint_code": "C", "name": "Charlotte Mint", "city": "Charlotte", "year_start": 1838, "year_end": 1861, "unmarked_periods": ""},
    {"mint_code": "D", "name": "Dahlonega Mint", "city": "Dahlonega", "year_start": 1838, "year_end": 1861, "unmarked_periods": ""},
    {"mint_code": "S", "name": "San Francisco Mint", "city": "San Francisco", "year_start": 1854, "year_end": None, "unmarked_periods": "1965-1967"},
    {"mint_code": "CC", "name": "Carson City Mint", "city": "Carson City", "year_start": 1870, "year_end": 1893, "unmarked_periods": ""},
    {"mint_code": "D", "name": "Denver Mint", "city": "Denver", "year_start": 1906, "year_end": None, "unmarked_periods": "1965-1967"},
    {"mint_code": "W", "name": "West Point Mint", "city": "West Point", "year_start": 1984, "year_end": None, "unmarked_periods": "1974-1986 cents"},
)

# Known never-struck regular federal date/mint combinations.
KNOWN_NONEXISTENT_ISSUES: frozenset[tuple[str, int, str]] = frozenset(
    {
        ("jefferson nickel", 1950, "S"),
        ("washington quarter", 1933, "P"),
        ("washington quarter", 1933, "D"),
        ("washington quarter", 1933, "S"),
        ("peace dollar", 1936, "P"),
        ("morgan dollar", 1905, "P"),
    }
)

US_2026_SCHEDULE: tuple[dict[str, Any], ...] = (
    {"series": "Semiquincentennial Quarter", "design": "Mayflower Compact", "denomination": "25 Cents", "circulating": True, "mintage": None, "mintage_status": "preliminary_pending_us_mint_report"},
    {"series": "Semiquincentennial Quarter", "design": "Revolutionary War", "denomination": "25 Cents", "circulating": True, "mintage": None, "mintage_status": "preliminary_pending_us_mint_report"},
    {"series": "Semiquincentennial Quarter", "design": "Declaration of Independence", "denomination": "25 Cents", "circulating": True, "mintage": None, "mintage_status": "preliminary_pending_us_mint_report"},
    {"series": "Semiquincentennial Quarter", "design": "U.S. Constitution", "denomination": "25 Cents", "circulating": True, "mintage": None, "mintage_status": "preliminary_pending_us_mint_report"},
    {"series": "Semiquincentennial Quarter", "design": "Gettysburg Address", "denomination": "25 Cents", "circulating": True, "mintage": None, "mintage_status": "preliminary_pending_us_mint_report"},
    {"series": "Semiquincentennial Quarter", "design": "July 4th Privy Quarter", "denomination": "25 Cents", "circulating": False, "privy": "JULY_4_250", "mintage": None, "mintage_status": "preliminary_pending_us_mint_report"},
    {"series": "Emerging Liberty", "design": "Emerging Liberty Dime", "denomination": "10 Cents", "circulating": True, "mintage": None, "mintage_status": "preliminary_pending_us_mint_report"},
    {"series": "Semiquincentennial Half Dollar", "design": "Passing the Torch", "denomination": "50 Cents", "circulating": True, "mintage": None, "mintage_status": "preliminary_pending_us_mint_report"},
    {"series": "Lincoln Cent", "design": "Semiquincentennial Collector Cent", "denomination": "1 Cent", "circulating": False, "mintage": None, "mintage_status": "collector_only_post_2025_cutoff"},
    {"series": "Jefferson Nickel", "design": "2026 Jefferson Nickel", "denomination": "5 Cents", "circulating": True, "mintage": None, "mintage_status": "preliminary_pending_us_mint_report"},
    {"series": "Native American $1 Coin", "design": "Oneida Allies", "denomination": "$1", "circulating": True, "mintage": None, "mintage_status": "preliminary_pending_us_mint_report"},
)

_PRIVY_ISSUES: dict[tuple[int, str], str] = {
    (2020, "V75"): "2020-W V75 WWII Privy Quarter / Eagle",
    (2024, "STAR"): "2024 American Silver Eagle Star Privy",
    (2025, "EAGLE"): "2025 American Silver Eagle Eagle Privy",
    (2026, "JULY_4_250"): "2026 Semiquincentennial July 4th Privy Quarter",
}


def resolve_us_mint_facility(mint_mark: str, year: int | None = None) -> dict[str, Any] | None:
    """Resolve a US mint mark to its facility, disambiguating D (Dahlonega vs Denver) by year."""
    code = (mint_mark or "").strip().upper()
    if not code:
        code = "P"
    matches = [f for f in US_MINT_FACILITIES if f["mint_code"] == code]
    if not matches:
        return None
    if year is None:
        return matches[0]
    for f in matches:
        start = int(f["year_start"])
        end = int(f["year_end"]) if f["year_end"] is not None else 9999
        if start <= int(year) <= end:
            return f
    return None


def check_us_issue_validity(
    *,
    series: str,
    year: int,
    mint_mark: str = "P",
    finish: str = "BUSINESS",
) -> list[str]:
    """Return non-blocking validity warnings for a US date/mint/series/finish tuple."""
    warnings: list[str] = []
    mm = (mint_mark or "P").strip().upper()
    ser_l = (series or "").strip().lower()
    yr = int(year)
    fin = (finish or "BUSINESS").strip().upper()

    if (ser_l, yr, mm) in KNOWN_NONEXISTENT_ISSUES:
        warnings.append(f"No regular federal issue is recorded for {yr}-{mm} {series}.")
    facility = resolve_us_mint_facility(mm, yr)
    if facility is None:
        warnings.append(f"Mint mark '{mm}' was not active in {yr}.")
    if ("cent" in ser_l) and yr >= 2026 and fin == "BUSINESS":
        warnings.append("Circulating US cent production ended in 2025; 2026+ cents are collector-only issues.")
    return warnings


def get_us_2026_schedule() -> list[dict[str, Any]]:
    return [dict(item) for item in US_2026_SCHEDULE]


def resolve_mint_mark_location(series: str, year: int) -> str:
    ser_l = (series or "").strip().lower()
    if "walking liberty" in ser_l:
        return "obverse" if int(year) <= 1916 else "reverse"
    if "morgan" in ser_l or "peace" in ser_l or "franklin" in ser_l:
        return "reverse"
    if "lincoln" in ser_l or "jefferson" in ser_l:
        return "obverse"
    return ""


def resolve_edge_type(series: str, year: int | None = None) -> str:
    ser_l = (series or "").strip().lower()
    if "saint-gaudens" in ser_l or "st. gaudens" in ser_l:
        return "lettered"
    if "presidential" in ser_l or "native american" in ser_l or "sacagawea" in ser_l:
        if year is None or int(year) >= 2007:
            return "lettered"
    if "lincoln" in ser_l or "jefferson" in ser_l:
        return "plain"
    if "morgan" in ser_l or "peace" in ser_l or "dime" in ser_l or "quarter" in ser_l or "half" in ser_l:
        return "reeded"
    return ""


def resolve_privy_issue(year: int, privy_code: str) -> str | None:
    return _PRIVY_ISSUES.get((int(year), (privy_code or "").strip().upper()))


def compute_annual_set_metal_content(coins: list[dict[str, Any]]) -> dict[str, str]:
    """Sum fine silver and fine gold troy ounces across an annual set's component coins."""
    ag = Decimal("0")
    au = Decimal("0")
    for coin in coins:
        metal = str(coin.get("metal_type") or "").upper()
        oz = Decimal(str(coin.get("fine_troy_oz") or "0"))
        qty = int(coin.get("quantity") or 1)
        if metal == "SILVER":
            ag += oz * qty
        elif metal == "GOLD":
            au += oz * qty
    return {"fine_silver_ozt": str(ag.quantize(Decimal("0.0001"))), "fine_gold_ozt": str(au.quantize(Decimal("0.0001")))}


def parse_us_mint_production_report(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize US Mint production report rows into intake proposal payloads."""
    out: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        yr = row.get("year")
        denom = str(row.get("denomination") or "").strip()
        mint = str(row.get("mint") or "").strip().upper()
        raw_mintage = row.get("mintage")
        mintage = int(str(raw_mintage).replace(",", "")) if raw_mintage not in (None, "") else None
        out.append(
            {
                "record_id": f"US_{yr}_{denom}_{mint}".replace(" ", "_"),
                "year": int(yr) if yr not in (None, "") else None,
                "denomination": denom,
                "mint": mint,
                "mintage": mintage,
                "status": str(row.get("status") or "preliminary").lower(),
                "as_of_date": str(row.get("as_of_date") or ""),
            }
        )
    return out
