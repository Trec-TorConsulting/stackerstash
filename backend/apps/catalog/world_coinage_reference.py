"""World coinage reference: calendar/numeral converters, silver schedules, legends, and ancient importers."""

from __future__ import annotations

from typing import Any

# Numeral translation tables (Eastern Arabic, Persian, Devanagari, CJK digits).
_NUMERAL_MAP = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹०१२३४५६७८९〇一二三四五六七八九",
    "0123456789012345678901234567890123456789",
)

_JAPANESE_ERA_BASE: dict[str, int] = {
    "MEIJI": 1867,
    "TAISHO": 1911,
    "SHOWA": 1925,
    "HEISEI": 1988,
    "REIWA": 2018,
}

# Verified circulating silver purity schedules for the 6 core world countries.
WORLD_SILVER_SCHEDULES: dict[str, tuple[dict[str, Any], ...]] = {
    "CANADA": (
        {"year_start": 1858, "year_end": 1919, "purities": ["0.925"], "label": "Sterling (.925)"},
        {"year_start": 1920, "year_end": 1966, "purities": ["0.800"], "label": "80% Silver"},
        {"year_start": 1967, "year_end": 1967, "purities": ["0.800", "0.500"], "label": "Transition (80% or 50%)"},
        {"year_start": 1968, "year_end": 1968, "purities": ["0.500"], "label": "50% Silver (pre-nickel transition)"},
    ),
    "UNITED KINGDOM": (
        {"year_start": 1816, "year_end": 1919, "purities": ["0.925"], "label": "Sterling (.925)"},
        {"year_start": 1920, "year_end": 1920, "purities": ["0.925", "0.500"], "label": "Transition (92.5% or 50%)"},
        {"year_start": 1921, "year_end": 1946, "purities": ["0.500"], "label": "50% Silver"},
    ),
    "AUSTRALIA": (
        {"year_start": 1910, "year_end": 1945, "purities": ["0.925"], "label": "Sterling (.925)"},
        {"year_start": 1946, "year_end": 1964, "purities": ["0.500"], "label": "50% Silver"},
    ),
    "MEXICO": (
        {"year_start": 1905, "year_end": 1919, "purities": ["0.800"], "label": "80% Silver"},
        {"year_start": 1920, "year_end": 1945, "purities": ["0.720"], "label": "Ley 0.720"},
    ),
    "GERMANY": (
        {"year_start": 1873, "year_end": 1918, "purities": ["0.900"], "label": "90% Silver (Mark)"},
        {"year_start": 1951, "year_end": 1974, "purities": ["0.625"], "label": "62.5% Silver (5 DM)"},
    ),
    "SWITZERLAND": (
        {"year_start": 1874, "year_end": 1967, "purities": ["0.835"], "label": "83.5% Silver (1/2, 1, 2 Fr)"},
    ),
}

_LEGEND_TO_ISSUER: tuple[tuple[str, str], ...] = (
    ("BUNDESREPUBLIK DEUTSCHLAND", "Germany"),
    ("DEUTSCHES REICH", "Germany"),
    ("CONFOEDERATIO HELVETICA", "Switzerland"),
    ("HELVETIA", "Switzerland"),
    ("ESTADOS UNIDOS MEXICANOS", "Mexico"),
    ("REPUBLIQUE FRANCAISE", "France"),
    ("RÉPUBLIQUE FRANÇAISE", "France"),
    ("MAGYARORSZAG", "Hungary"),
    ("MAGYARORSZÁG", "Hungary"),
    ("NEDERLAND", "Netherlands"),
    ("SVERIGE", "Sweden"),
    ("NORGE", "Norway"),
    ("DANMARK", "Denmark"),
    ("OSTERREICH", "Austria"),
    ("ÖSTERREICH", "Austria"),
    ("NIPPON", "Japan"),
    ("日本国", "Japan"),
    ("SHQIPERIA", "Albania"),
    ("POLSKA", "Poland"),
    ("ESPANA", "Spain"),
    ("ESPAÑA", "Spain"),
    ("ITALIA", "Italy"),
    ("CANADA", "Canada"),
    ("AUSTRALIA", "Australia"),
)

_ATTESTED_ANCIENT_LEGENDS: dict[str, list[dict[str, str]]] = {
    "IMP CAES": [{"expansion": "Imperator Caesar", "note": "Shared imperial title across multiple Roman emperors", "ambiguous": "true"}],
    "DIVVS AVGVSTVS": [{"expansion": "Divus Augustus", "ruler": "Augustus (posthumous)", "ambiguous": "false"}],
    "M ANTONINVS": [{"expansion": "Marcus Antoninus", "note": "Used by Marcus Aurelius, Caracalla, and Elagabalus", "ambiguous": "true"}],
    "S C": [{"expansion": "Senatus Consulto", "note": "By decree of the Senate (bronze coinage)", "ambiguous": "false"}],
}

PROVIDER_CACHE_TTL_DAYS: dict[str, int] = {
    "OCRE": 90,
    "CRRO": 90,
    "PELLA": 90,
    "NUMISTA": 30,
    "ECB": 1,
}


def normalize_non_western_numerals(text: str) -> str:
    return (text or "").translate(_NUMERAL_MAP)


def convert_calendar_year(calendar: str, year: int, era: str = "") -> int:
    """Convert non-Gregorian coin year into approximate Gregorian year."""
    cal = (calendar or "").strip().upper()
    yr = int(year)
    if cal == "HIJRI":
        return round(yr * 0.970224 + 621.5774)
    if cal == "SHAMSI":
        return yr + 621
    if cal == "THAI_BE":
        return yr - 543
    if cal == "ROC":
        return yr + 1911
    if cal == "JAPANESE_ERA":
        base = _JAPANESE_ERA_BASE.get((era or "").strip().upper())
        if base is None:
            raise ValueError(f"Unknown Japanese era: {era!r}")
        return base + yr
    if cal == "HEBREW":
        return yr - 3760
    if cal == "ETHIOPIAN":
        return yr + 7
    raise ValueError(f"Unsupported calendar: {calendar!r}")


def lookup_world_silver_purities(country: str, year: int) -> list[dict[str, Any]]:
    """Return matching silver purity entries (multiple on transition years)."""
    sched = WORLD_SILVER_SCHEDULES.get((country or "").strip().upper(), ())
    yr = int(year)
    return [dict(row) for row in sched if int(row["year_start"]) <= yr <= int(row["year_end"])]


def resolve_issuer_from_legend(text: str) -> str | None:
    upper = (text or "").strip().upper()
    for needle, issuer in _LEGEND_TO_ISSUER:
        if needle in upper:
            return issuer
    return None


def decode_ancient_legend_attested(text: str) -> list[dict[str, str]]:
    upper = (text or "").strip().upper()
    hits: list[dict[str, str]] = []
    for key, entries in _ATTESTED_ANCIENT_LEGENDS.items():
        if key in upper:
            hits.extend(dict(e, legend=key) for e in entries)
    return hits


def parse_nomisma_linked_record(provider: str, raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize OCRE, CRRO, or PELLA linked-data records with required CC-BY-SA/ODC attribution."""
    prov = (provider or "").strip().upper()
    if prov not in {"OCRE", "CRRO", "PELLA"}:
        raise ValueError(f"Unsupported Nomisma provider: {provider!r}")
    return {
        "provider": prov,
        "external_id": str(raw.get("id") or ""),
        "title": str(raw.get("title") or raw.get("label") or ""),
        "authority": str(raw.get("authority") or ""),
        "denomination": str(raw.get("denomination") or ""),
        "material": str(raw.get("material") or ""),
        "license": "ODC-By-1.0 / CC-BY-SA-4.0",
        "attribution": f"American Numismatic Society — {prov}",
    }


def get_provider_cache_ttl_days(provider: str) -> int:
    return PROVIDER_CACHE_TTL_DAYS.get((provider or "").strip().upper(), 30)
