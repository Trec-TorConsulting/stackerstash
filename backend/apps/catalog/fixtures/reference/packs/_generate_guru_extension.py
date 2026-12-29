#!/usr/bin/env python3
"""Generate expanded guru static-reference packs (US gaps + world CORE).

Run from repo root:

    python backend/apps/catalog/fixtures/reference/packs/_generate_guru_extension.py

Merges new packs into manifest.json alongside classic packs from _generate_packs.py.
Facts only — no price grids. Mintage null when not curated; key dates flagged.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = "US_MINT_PUBLISHED"
CURATED = "STACKER_STASH_CURATED"
WORLD = "STACKER_STASH_CURATED"
ALLOWED = {SOURCE, CURATED, "STATIC_SEED", "ROYAL_CANADIAN_MINT", "ROYAL_MINT_UK", "SA_MINT", "BANXICO"}

MINT_NAMES = {
    "": "U.S. Mint (Philadelphia)",
    "P": "U.S. Mint (Philadelphia)",
    "D": "U.S. Mint (Denver)",
    "S": "U.S. Mint (San Francisco)",
    "W": "U.S. Mint (West Point)",
    "O": "U.S. Mint (New Orleans)",
}


def dump(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def presets() -> dict[str, dict]:
    return {
        "cent_cu": dict(
            metal_type="COPPER",
            purity="0.950000",
            weight_value="0.099990",
            weight_unit="OZ_T",
            fine_troy_oz="0.094990",
            gross_weight_grams="3.1100",
            diameter_mm="19.05",
            thickness_mm="1.52",
            edge_type="Plain",
            composition="95% Copper, 5% Tin/Zinc",
        ),
        "cent_zn": dict(
            metal_type="COPPER",
            purity="0.000000",
            weight_value="0.080380",
            weight_unit="OZ_T",
            fine_troy_oz="0.000000",
            gross_weight_grams="2.5000",
            diameter_mm="19.05",
            thickness_mm="1.52",
            edge_type="Plain",
            composition="Copper-plated zinc (97.5% zinc, 2.5% copper)",
        ),
        "nickel": dict(
            metal_type="NICKEL",
            purity="0.000000",
            weight_value="0.160750",
            weight_unit="OZ_T",
            fine_troy_oz="0.000000",
            gross_weight_grams="5.0000",
            diameter_mm="21.20",
            thickness_mm="1.95",
            edge_type="Plain",
            composition="75% Copper, 25% Nickel",
        ),
        "war_nickel": dict(
            metal_type="SILVER",
            purity="0.350000",
            weight_value="0.056260",
            weight_unit="OZ_T",
            fine_troy_oz="0.056260",
            gross_weight_grams="5.0000",
            diameter_mm="21.20",
            thickness_mm="1.95",
            edge_type="Plain",
            composition="56% Copper, 35% Silver, 9% Manganese",
        ),
        "dime90": dict(
            metal_type="SILVER",
            purity="0.900000",
            weight_value="0.072340",
            weight_unit="OZ_T",
            fine_troy_oz="0.072340",
            gross_weight_grams="2.5000",
            diameter_mm="17.90",
            thickness_mm="1.30",
            edge_type="Reeded",
            composition="90% Silver, 10% Copper",
        ),
        "quarter90": dict(
            metal_type="SILVER",
            purity="0.900000",
            weight_value="0.180840",
            weight_unit="OZ_T",
            fine_troy_oz="0.180840",
            gross_weight_grams="6.2500",
            diameter_mm="24.30",
            thickness_mm="1.75",
            edge_type="Reeded",
            composition="90% Silver, 10% Copper",
        ),
        "quarterclad": dict(
            metal_type="CLAD",
            purity="0.000000",
            weight_value="0.000000",
            weight_unit="OZ_T",
            fine_troy_oz="0.000000",
            gross_weight_grams="5.6700",
            diameter_mm="24.30",
            thickness_mm="1.75",
            edge_type="Reeded",
            composition="Copper-nickel clad",
        ),
        "half90": dict(
            metal_type="SILVER",
            purity="0.900000",
            weight_value="0.361690",
            weight_unit="OZ_T",
            fine_troy_oz="0.361690",
            gross_weight_grams="12.5000",
            diameter_mm="30.60",
            thickness_mm="1.80",
            edge_type="Reeded",
            composition="90% Silver, 10% Copper",
        ),
        "dollar_clad": dict(
            metal_type="CLAD",
            purity="0.000000",
            weight_value="0.000000",
            weight_unit="OZ_T",
            fine_troy_oz="0.000000",
            gross_weight_grams="8.1000",
            diameter_mm="26.50",
            thickness_mm="2.00",
            edge_type="Reeded",
            composition="Copper-nickel clad",
        ),
        "ike_cu_ni": dict(
            metal_type="CLAD",
            purity="0.000000",
            weight_value="0.000000",
            weight_unit="OZ_T",
            fine_troy_oz="0.000000",
            gross_weight_grams="22.6800",
            diameter_mm="38.10",
            thickness_mm="2.58",
            edge_type="Reeded",
            composition="Copper-nickel clad",
        ),
        "ike_40": dict(
            metal_type="SILVER",
            purity="0.400000",
            weight_value="0.316100",
            weight_unit="OZ_T",
            fine_troy_oz="0.316100",
            gross_weight_grams="24.5900",
            diameter_mm="38.10",
            thickness_mm="2.58",
            edge_type="Reeded",
            composition="40% Silver clad",
        ),
        "gold_1oz": dict(
            metal_type="GOLD",
            purity="0.916700",
            weight_value="1.000000",
            weight_unit="OZ_T",
            fine_troy_oz="1.000000",
            gross_weight_grams="33.9300",
            diameter_mm="32.70",
            thickness_mm="2.87",
            edge_type="Reeded",
            composition="22K gold (91.67% Au)",
        ),
        "gold_half": dict(
            metal_type="GOLD",
            purity="0.916700",
            weight_value="0.500000",
            weight_unit="OZ_T",
            fine_troy_oz="0.500000",
            gross_weight_grams="16.9660",
            diameter_mm="27.00",
            thickness_mm="2.15",
            edge_type="Reeded",
            composition="22K gold (91.67% Au)",
        ),
        "gold_quarter": dict(
            metal_type="GOLD",
            purity="0.916700",
            weight_value="0.250000",
            weight_unit="OZ_T",
            fine_troy_oz="0.250000",
            gross_weight_grams="8.4830",
            diameter_mm="22.00",
            thickness_mm="1.83",
            edge_type="Reeded",
            composition="22K gold (91.67% Au)",
        ),
        "gold_tenth": dict(
            metal_type="GOLD",
            purity="0.916700",
            weight_value="0.100000",
            weight_unit="OZ_T",
            fine_troy_oz="0.100000",
            gross_weight_grams="3.3930",
            diameter_mm="16.50",
            thickness_mm="1.19",
            edge_type="Reeded",
            composition="22K gold (91.67% Au)",
        ),
        "ag_1oz999": dict(
            metal_type="SILVER",
            purity="0.999900",
            weight_value="1.000000",
            weight_unit="OZ_T",
            fine_troy_oz="1.000000",
            gross_weight_grams="31.1030",
            diameter_mm="38.00",
            thickness_mm="3.29",
            edge_type="Reeded",
            composition="99.99% Silver",
        ),
        "ag_1oz999_mx": dict(
            metal_type="SILVER",
            purity="0.999000",
            weight_value="1.000000",
            weight_unit="OZ_T",
            fine_troy_oz="1.000000",
            gross_weight_grams="31.1030",
            diameter_mm="40.00",
            thickness_mm="3.00",
            edge_type="Reeded",
            composition="99.9% Silver",
        ),
        "au_1oz9999": dict(
            metal_type="GOLD",
            purity="0.999900",
            weight_value="1.000000",
            weight_unit="OZ_T",
            fine_troy_oz="1.000000",
            gross_weight_grams="31.1030",
            diameter_mm="30.00",
            thickness_mm="2.80",
            edge_type="Reeded",
            composition="99.99% Gold",
        ),
        "krug_1oz": dict(
            metal_type="GOLD",
            purity="0.916700",
            weight_value="1.000000",
            weight_unit="OZ_T",
            fine_troy_oz="1.000000",
            gross_weight_grams="33.9300",
            diameter_mm="32.77",
            thickness_mm="2.84",
            edge_type="Reeded",
            composition="22K gold (91.67% Au)",
        ),
        "ca_dollar_80": dict(
            metal_type="SILVER",
            purity="0.800000",
            weight_value="0.600000",
            weight_unit="OZ_T",
            fine_troy_oz="0.600000",
            gross_weight_grams="23.3300",
            diameter_mm="36.00",
            thickness_mm="2.84",
            edge_type="Reeded",
            composition="80% Silver, 20% Copper",
        ),
        "uk_crown_925": dict(
            metal_type="SILVER",
            purity="0.925000",
            weight_value="0.841000",
            weight_unit="OZ_T",
            fine_troy_oz="0.841000",
            gross_weight_grams="28.2800",
            diameter_mm="38.61",
            thickness_mm="2.50",
            edge_type="Reeded",
            composition="Sterling silver (92.5% Ag)",
        ),
        "ca_dime_80": dict(
            metal_type="SILVER",
            purity="0.800000",
            weight_value="0.060000",
            weight_unit="OZ_T",
            fine_troy_oz="0.060000",
            gross_weight_grams="2.3300",
            diameter_mm="18.03",
            thickness_mm="1.22",
            edge_type="Reeded",
            composition="80% Silver, 20% Copper",
        ),
        "ca_quarter_80": dict(
            metal_type="SILVER",
            purity="0.800000",
            weight_value="0.150000",
            weight_unit="OZ_T",
            fine_troy_oz="0.150000",
            gross_weight_grams="5.8300",
            diameter_mm="23.88",
            thickness_mm="1.58",
            edge_type="Reeded",
            composition="80% Silver, 20% Copper",
        ),
        "ca_half_80": dict(
            metal_type="SILVER",
            purity="0.800000",
            weight_value="0.300000",
            weight_unit="OZ_T",
            fine_troy_oz="0.300000",
            gross_weight_grams="11.6600",
            diameter_mm="29.72",
            thickness_mm="2.15",
            edge_type="Reeded",
            composition="80% Silver, 20% Copper",
        ),
        "uk_shilling_925": dict(
            metal_type="SILVER",
            purity="0.925000",
            weight_value="0.168200",
            weight_unit="OZ_T",
            fine_troy_oz="0.168200",
            gross_weight_grams="5.6600",
            diameter_mm="23.60",
            thickness_mm="1.73",
            edge_type="Reeded",
            composition="Sterling silver (92.5% Ag) pre-1920; .500 Ag 1920-1946",
        ),
        "uk_florin_925": dict(
            metal_type="SILVER",
            purity="0.925000",
            weight_value="0.336400",
            weight_unit="OZ_T",
            fine_troy_oz="0.336400",
            gross_weight_grams="11.3100",
            diameter_mm="28.50",
            thickness_mm="2.03",
            edge_type="Reeded",
            composition="Sterling silver (92.5% Ag) pre-1920; .500 Ag 1920-1946",
        ),
        "uk_halfcrown_925": dict(
            metal_type="SILVER",
            purity="0.925000",
            weight_value="0.420500",
            weight_unit="OZ_T",
            fine_troy_oz="0.420500",
            gross_weight_grams="14.1400",
            diameter_mm="32.30",
            thickness_mm="2.20",
            edge_type="Reeded",
            composition="Sterling silver (92.5% Ag) pre-1920; .500 Ag 1920-1946",
        ),
        "uk_2pound_bi": dict(
            metal_type="CLAD",
            purity="0.000000",
            weight_value="0.000000",
            weight_unit="OZ_T",
            fine_troy_oz="0.000000",
            gross_weight_grams="12.0000",
            diameter_mm="28.40",
            thickness_mm="2.50",
            edge_type="Milled with incuse lettering",
            composition="Bimetallic: Cu-Ni center, Nickel-brass ring",
        ),
        "seated_half_dime": dict(
            metal_type="SILVER",
            purity="0.900000",
            weight_value="0.036170",
            weight_unit="OZ_T",
            fine_troy_oz="0.036170",
            gross_weight_grams="1.2400",
            diameter_mm="15.50",
            thickness_mm="0.90",
            edge_type="Reeded",
            composition="90% Silver, 10% Copper",
        ),
        "indian_cuni": dict(
            metal_type="COPPER",
            purity="0.880000",
            weight_value="0.150140",
            weight_unit="OZ_T",
            fine_troy_oz="0.000000",
            gross_weight_grams="4.6700",
            diameter_mm="19.05",
            thickness_mm="1.80",
            edge_type="Plain",
            composition="88% Copper, 12% Nickel",
        ),
        "dollar_manganese": dict(
            metal_type="CLAD",
            purity="0.000000",
            weight_value="0.000000",
            weight_unit="OZ_T",
            fine_troy_oz="0.000000",
            gross_weight_grams="8.1000",
            diameter_mm="26.49",
            thickness_mm="2.00",
            edge_type="Plain / Lettered",
            composition="Manganese-brass clad over pure copper core",
        ),
        "ag_1oz999_phil": dict(
            metal_type="SILVER",
            purity="0.999000",
            weight_value="1.000000",
            weight_unit="OZ_T",
            fine_troy_oz="1.000000",
            gross_weight_grams="31.1030",
            diameter_mm="37.00",
            thickness_mm="3.20",
            edge_type="Smooth",
            composition="99.9% Silver",
        ),
        "au_1oz9999_phil": dict(
            metal_type="GOLD",
            purity="0.999900",
            weight_value="1.000000",
            weight_unit="OZ_T",
            fine_troy_oz="1.000000",
            gross_weight_grams="31.1030",
            diameter_mm="37.00",
            thickness_mm="2.00",
            edge_type="Reeded",
            composition="99.99% Gold",
        ),
        "ag_1oz958_brit": dict(
            metal_type="SILVER",
            purity="0.958000",
            weight_value="1.000000",
            weight_unit="OZ_T",
            fine_troy_oz="1.000000",
            gross_weight_grams="32.4500",
            diameter_mm="40.00",
            thickness_mm="3.10",
            edge_type="Reeded",
            composition="95.8% Britannia Silver",
        ),
        "ag_1oz999_brit": dict(
            metal_type="SILVER",
            purity="0.999000",
            weight_value="1.000000",
            weight_unit="OZ_T",
            fine_troy_oz="1.000000",
            gross_weight_grams="31.2100",
            diameter_mm="38.61",
            thickness_mm="3.00",
            edge_type="Reeded",
            composition="99.9% Silver",
        ),
        "au_1oz9167_brit": dict(
            metal_type="GOLD",
            purity="0.916700",
            weight_value="1.000000",
            weight_unit="OZ_T",
            fine_troy_oz="1.000000",
            gross_weight_grams="34.0500",
            diameter_mm="32.69",
            thickness_mm="2.79",
            edge_type="Reeded",
            composition="22K Gold (91.67% Au)",
        ),
        "au_1oz9999_brit": dict(
            metal_type="GOLD",
            purity="0.999900",
            weight_value="1.000000",
            weight_unit="OZ_T",
            fine_troy_oz="1.000000",
            gross_weight_grams="31.1030",
            diameter_mm="32.69",
            thickness_mm="2.79",
            edge_type="Reeded",
            composition="99.99% Gold",
        ),
        "ag_1oz999_mx_old": dict(
            metal_type="SILVER",
            purity="0.999000",
            weight_value="1.000000",
            weight_unit="OZ_T",
            fine_troy_oz="1.000000",
            gross_weight_grams="31.1030",
            diameter_mm="36.00",
            thickness_mm="4.00",
            edge_type="Lettered",
            composition="99.9% Silver",
        ),
        "half40": dict(
            metal_type="SILVER",
            purity="0.400000",
            weight_value="0.147900",
            weight_unit="OZ_T",
            fine_troy_oz="0.147900",
            gross_weight_grams="11.5000",
            diameter_mm="30.61",
            thickness_mm="2.15",
            edge_type="Reeded",
            composition="40% Silver clad",
        ),
    }


PRESETS = presets()


def row(
    *,
    ref_key: str,
    title: str,
    country: str,
    series: str,
    denomination: str,
    preset: str,
    year: int | None = None,
    year_end: int | None = None,
    mint: str = "",
    mintage: int | None = None,
    is_key: bool = False,
    item_kind: str = "COIN",
    source: str = CURATED,
    keywords: list[str] | None = None,
    extra: dict | None = None,
    mint_name: str | None = None,
) -> dict:
    spec = dict(PRESETS[preset])
    y0 = year
    y1 = year_end if year_end is not None else year
    mark = f"-{mint}" if mint else ""
    out = {
        "ref_key": ref_key,
        "item_kind": item_kind,
        "title": title,
        "country": country,
        "series": series,
        "denomination": denomination,
        "year_start": y0,
        "year_end": y1,
        "mint_or_refiner": mint_name or (MINT_NAMES.get(mint, mint) if country == "United States" else mint_name or ""),
        "valid_mint_marks": [mint] if mint else ([""] if country == "United States" else []),
        "mintage": mintage,
        "is_key_date": is_key,
        "is_high_counterfeit_risk": bool(is_key and item_kind in {"COIN", "BULLION"}),
        "catalog_numbers": {},
        "keywords": keywords
        or (
            [f"{year}{mark} {series.upper()}", f"{year} {series.upper()}"]
            if year and mark
            else ([f"{year} {series.upper()}"] if year else [series.upper()])
        ),
        "secondary_keywords": [series.upper()],
        "extra_specs": dict(extra or {}),
        "sync_tier": "STATIC",
        "source_name": source,
    }
    if mint and mark not in title and year:
        pass
    out.update(spec)
    # dedupe keywords
    seen = set()
    kw = []
    for k in out["keywords"]:
        u = str(k).upper()
        if u and u not in seen:
            seen.add(u)
            kw.append(u)
    out["keywords"] = kw
    return out


def year_mint_grid(
    *,
    prefix: str,
    series: str,
    denomination: str,
    preset: str,
    years: range,
    mints: list[str],
    country: str = "United States",
    key_dates: dict[tuple[int, str], int] | None = None,
    skip: set[tuple[int, str]] | None = None,
    preset_for_year=None,
    title_fn=None,
    source: str = CURATED,
    item_kind: str = "COIN",
    extra_fn=None,
) -> list[dict]:
    key_dates = key_dates or {}
    skip = skip or set()
    rows = []
    for y in years:
        for m in mints:
            if (y, m) in skip:
                continue
            p = preset_for_year(y, m) if preset_for_year else preset
            mintage = key_dates.get((y, m))
            is_key = (y, m) in key_dates
            mark = f"-{m}" if m else ""
            title = title_fn(y, m) if title_fn else f"{y}{mark} {series}"
            ref = f"{prefix}_{y}"
            if m:
                ref += f"_{m.lower()}"
            rows.append(
                row(
                    ref_key=ref,
                    title=title,
                    country=country,
                    series=series,
                    denomination=denomination,
                    preset=p,
                    year=y,
                    mint=m,
                    mintage=mintage,
                    is_key=is_key,
                    source=source if mintage is not None else CURATED,
                    item_kind=item_kind,
                    extra=extra_fn(y, m) if extra_fn else None,
                    keywords=(
                        [f"{y}-{m} {series.upper()}", f"{y} {series.upper()}"]
                        if m
                        else [f"{y} {series.upper()}"]
                    ),
                )
            )
    return rows


# ---------------------------------------------------------------------------
# US packs
# ---------------------------------------------------------------------------

LINCOLN_MEMORIAL_KEYS = {
    (1960, ""): None,  # small date flagged in extra below
    (1970, "S"): 350280000,  # includes small date; key is small date variety
    (1972, ""): None,
    (1982, ""): None,  # transition year
    (1983, ""): None,
    (1995, ""): None,  # doubled die
}

JEFFERSON_KEYS = {
    (1939, "D"): 3515000,
    (1939, "S"): 6527000,
    (1950, "D"): 2630000,
    (1938, "D"): 5340000,
    (1938, "S"): 4115000,
}


def us_lincoln_memorial_shield() -> list[dict]:
    def preset_for(y, m):
        if y < 1982:
            return "cent_cu"
        if y == 1982:
            return "cent_cu"  # both compositions; zinc also exists
        return "cent_zn"

    def extra(y, m):
        e = {"design": "Memorial" if y < 2010 else "Shield"}
        if y == 1982:
            e["composition_transition"] = "1982 struck in both bronze and zinc; weigh to confirm."
        if y == 1960 and m in {"", "D"}:
            e["varieties"] = ["Small Date", "Large Date"]
        if y == 1970 and m == "S":
            e["varieties"] = ["Small Date", "Large Date"]
            e["key_tier"] = "SEMI_KEY"
        if y == 1972 and m == "":
            e["varieties"] = ["1972 Doubled Die Obverse"]
        if 2009 <= y <= 2009:
            e["bicentennial_designs"] = True
        return e

    memorial = year_mint_grid(
        prefix="us_lincoln_mem",
        series="Lincoln Memorial Cent",
        denomination="1 Cent",
        preset="cent_cu",
        years=range(1959, 2009),
        mints=["", "D", "S"],
        skip={(y, "S") for y in range(1959, 1968)},  # proofs not always circulating
        preset_for_year=preset_for,
        extra_fn=extra,
        key_dates={
            (1970, "S"): 690560004,
            (1995, ""): 6411440000,
        },
        source=SOURCE,
    )
    # mark a few keys
    for r in memorial:
        if r["ref_key"] == "us_lincoln_mem_1970_s":
            r["is_key_date"] = True
            r["extra_specs"]["key_tier"] = "SEMI_KEY"
        if r["year_start"] == 1982:
            r["is_key_date"] = False
            r["extra_specs"]["key_tier"] = "TRANSITION"

    shield = year_mint_grid(
        prefix="us_lincoln_shield",
        series="Lincoln Shield Cent",
        denomination="1 Cent",
        preset="cent_zn",
        years=range(2010, 2027),
        mints=["", "D", "S"],
        preset_for_year=lambda y, m: "cent_zn",
        extra_fn=lambda y, m: {"design": "Union Shield"},
        source=SOURCE,
    )
    # 2009 bicentennial type rows
    bicent = []
    for design, slug in [
        ("Birthplace", "birthplace"),
        ("Formative Years", "formative"),
        ("Professional Life", "professional"),
        ("Presidency", "presidency"),
    ]:
        for m in ["", "D", "S"]:
            mark = f"-{m}" if m else ""
            bicent.append(
                row(
                    ref_key=f"us_lincoln_2009_{slug}" + (f"_{m.lower()}" if m else ""),
                    title=f"2009{mark} Lincoln Cent — {design}",
                    country="United States",
                    series="Lincoln Bicentennial Cent",
                    denomination="1 Cent",
                    preset="cent_cu" if m == "S" else "cent_zn",
                    year=2009,
                    mint=m,
                    source=SOURCE,
                    extra={"bicentennial_design": design},
                    keywords=[
                        f"2009-{m} LINCOLN {design.upper()}" if m else f"2009 LINCOLN {design.upper()}",
                        f"2009 LINCOLN BICENTENNIAL {design.upper()}",
                    ],
                )
            )
    return memorial + shield + bicent


def us_jefferson_nickels() -> list[dict]:
    def preset_for(y, m):
        if y in {1942, 1943, 1944, 1945} and (m in {"P", "S"} or (y > 1942 and m == "D")):
            return "war_nickel"
        return "nickel"

    def extra(y, m):
        e = {}
        if preset_for(y, m) == "war_nickel":
            e["war_nickel"] = True
            e["large_mint_mark_above_Monticello"] = True
        if y == 2004:
            e["westward_journey"] = "Peace Medal / Keelboat"
        if y == 2005:
            e["westward_journey"] = "American Bison / Ocean in View"
        if y >= 2006:
            e["return_to_Monticello"] = True
        return e

    # Pre-war / standard: 1938-2026 P D S (P mint mark from 1980 on nickels commonly)
    rows = year_mint_grid(
        prefix="us_jefferson",
        series="Jefferson Nickel",
        denomination="5 Cents",
        preset="nickel",
        years=range(1938, 2027),
        mints=["", "D", "S", "P"],
        skip={(y, "P") for y in range(1938, 1980)}
        | {(y, "S") for y in range(1955, 1968)}  # San Fran circulating sparse
        | {(1942, "P"), (1950, "S")},  # 1942-P war handled below; no 1950-S nickel exists
        preset_for_year=preset_for,
        extra_fn=extra,
        key_dates={
            (1939, "D"): 3514000,
            (1939, "S"): 6630000,
            (1950, "D"): 2630030,
            (1938, "D"): 5376000,
            (1938, "S"): 4105000,
        },
        source=SOURCE,
    )
    # Explicit war nickel P mint 1942-1945
    for y in (1942, 1943, 1944, 1945):
        for m in ["P", "D", "S"]:
            if y == 1942 and m == "S":
                continue  # 1942-S war exists; keep
            ref = f"us_jefferson_{y}_{m.lower()}_war"
            if any(r["ref_key"] == f"us_jefferson_{y}_{m.lower()}" for r in rows):
                # upgrade existing
                for r in rows:
                    if r["ref_key"] == f"us_jefferson_{y}_{m.lower()}" and preset_for(y, m) == "war_nickel":
                        r.update(PRESETS["war_nickel"])
                        r["extra_specs"]["war_nickel"] = True
                        r["composition"] = PRESETS["war_nickel"]["composition"]
            else:
                rows.append(
                    row(
                        ref_key=ref,
                        title=f"{y}-{m} Jefferson War Nickel",
                        country="United States",
                        series="Jefferson Nickel",
                        denomination="5 Cents",
                        preset="war_nickel",
                        year=y,
                        mint=m,
                        source=SOURCE,
                        extra={"war_nickel": True},
                        keywords=[f"{y}-{m} JEFFERSON WAR NICKEL", f"{y} JEFFERSON WAR NICKEL"],
                    )
                )
    return rows


def us_indian_head_cents() -> list[dict]:
    keys = {
        (1877, ""): 852500,
        (1908, "S"): 1145000,
        (1909, "S"): 309000,
        (1873, ""): 0,  # open/closed 3 — leave mintage null, flag key varieties
    }
    return year_mint_grid(
        prefix="us_indian",
        series="Indian Head Cent",
        denomination="1 Cent",
        preset="cent_cu",
        preset_for_year=lambda y, m: "indian_cuni" if 1859 <= y <= 1863 else "cent_cu",
        years=range(1859, 1910),
        mints=["", "S"],
        skip={(y, "S") for y in range(1859, 1908)},
        key_dates={
            (1877, ""): 852500,
            (1908, "S"): 1145000,
            (1909, "S"): 309000,
            (1864, ""): 0,
        },
        extra_fn=lambda y, m: {"bronze_from": 1864} if y >= 1864 else {"copper_nickel": True},
        source=SOURCE,
    )


def us_barber() -> list[dict]:
    rows = []
    for series, denom, preset, prefix, y0, y1, keys in [
        ("Barber Dime", "10 Cents", "dime90", "us_barber_dime", 1892, 1916, {(1895, "O"): 440000, (1894, "S"): 24}),
        ("Barber Quarter", "25 Cents", "quarter90", "us_barber_quarter", 1892, 1916, {(1901, "S"): 72864, (1896, "S"): 188039, (1913, "S"): 40000}),
        ("Barber Half Dollar", "50 Cents", "half90", "us_barber_half", 1892, 1915, {(1892, "O"): 390000, (1892, "S"): 1160000, (1897, "S"): 933000}),
    ]:
        rows.extend(
            year_mint_grid(
                prefix=prefix,
                series=series,
                denomination=denom,
                preset=preset,
                years=range(y0, y1 + 1),
                mints=["", "O", "S", "D"],
                skip={(y, "D") for y in range(y0, 1906)} | ({(1894, "S")} if "Dime" in series else set()),
                key_dates={k: v for k, v in keys.items() if v},
                source=SOURCE,
            )
        )
    # Force 1894-S Barber dime key
    rows.append(
        row(
            ref_key="us_barber_dime_1894_s",
            title="1894-S Barber Dime",
            country="United States",
            series="Barber Dime",
            denomination="10 Cents",
            preset="dime90",
            year=1894,
            mint="S",
            mintage=24,
            is_key=True,
            source=SOURCE,
            extra={"key_tier": "KEY_DATE", "legendary": True},
            keywords=["1894-S BARBER DIME", "1894 BARBER DIME"],
        )
    )
    return rows


def us_seated_majors() -> list[dict]:
    """Representative Seated Liberty type + key date rows (not every date)."""
    rows = []
    types = [
        ("us_seated_half_dime_type", "Seated Liberty Half Dime", "5 Cents", "seated_half_dime", 1837, 1873),
        ("us_seated_dime_type", "Seated Liberty Dime", "10 Cents", "dime90", 1837, 1891),
        ("us_seated_quarter_type", "Seated Liberty Quarter", "25 Cents", "quarter90", 1838, 1891),
        ("us_seated_half_type", "Seated Liberty Half Dollar", "50 Cents", "half90", 1839, 1891),
        ("us_seated_dollar_type", "Seated Liberty Dollar", "$1", "dollar_clad", 1840, 1873),
    ]
    # Seated dollar uses silver 90% — override
    for ref, series, denom, preset, y0, y1 in types:
        p = "half90" if "Dollar" in series and "Half" not in series else preset
        if "Dollar" in series and "Half" not in series:
            p = "dime90"  # wrong — use dollar90-like via half90 weight wrong
        # Use quarter/half/dime presets; for dollar craft custom
        if series.endswith("Dollar") and not series.startswith("Seated Liberty Half"):
            r = row(
                ref_key=ref,
                title=f"Seated Liberty Dollar ({y0}-{y1})",
                country="United States",
                series=series,
                denomination="$1",
                preset="half90",
                year=y0,
                year_end=y1,
                source=CURATED,
                extra={
                    "type_row": True,
                    "gross_weight_grams_override": "26.7300",
                    "fine_troy_oz": "0.773440",
                    "composition": "90% Silver, 10% Copper",
                },
                keywords=["SEATED LIBERTY DOLLAR"],
            )
            r.update(
                dict(
                    metal_type="SILVER",
                    purity="0.900000",
                    weight_value="0.773440",
                    fine_troy_oz="0.773440",
                    gross_weight_grams="26.7300",
                    diameter_mm="38.10",
                    composition="90% Silver, 10% Copper",
                )
            )
            rows.append(r)
        else:
            rows.append(
                row(
                    ref_key=ref,
                    title=f"{series} ({y0}-{y1})",
                    country="United States",
                    series=series,
                    denomination=denom,
                    preset=preset,
                    year=y0,
                    year_end=y1,
                    source=CURATED,
                    extra={"type_row": True},
                    keywords=[series.upper()],
                )
            )
    # Famous keys
    for ref, title, series, denom, preset, year, mint, mintage in [
        ("us_seated_dime_1873_cc_na", "1873-CC Seated Liberty Dime No Arrows", "Seated Liberty Dime", "10 Cents", "dime90", 1873, "CC", 12400),
        ("us_seated_quarter_1870_cc", "1870-CC Seated Liberty Quarter", "Seated Liberty Quarter", "25 Cents", "quarter90", 1870, "CC", 8340),
        ("us_seated_half_1878_s", "1878-S Seated Liberty Half Dollar", "Seated Liberty Half Dollar", "50 Cents", "half90", 1878, "S", 12000),
        ("us_seated_dollar_1870_s", "1870-S Seated Liberty Dollar", "Seated Liberty Dollar", "$1", "half90", 1870, "S", 12),
    ]:
        r = row(
            ref_key=ref,
            title=title,
            country="United States",
            series=series,
            denomination=denom,
            preset=preset,
            year=year,
            mint=mint,
            mintage=mintage,
            is_key=True,
            source=SOURCE,
            mint_name=f"U.S. Mint ({'Carson City' if mint == 'CC' else mint})",
            extra={"key_tier": "KEY_DATE"},
            keywords=[f"{year}-{mint} {series.upper()}", f"{year} {series.upper()}"],
        )
        if denom == "$1":
            r.update(
                dict(
                    metal_type="SILVER",
                    purity="0.900000",
                    weight_value="0.773440",
                    fine_troy_oz="0.773440",
                    gross_weight_grams="26.7300",
                    diameter_mm="38.10",
                    composition="90% Silver, 10% Copper",
                )
            )
        rows.append(r)
    return rows


def us_modern_dollars() -> list[dict]:
    rows = []
    # Eisenhower
    rows.extend(
        year_mint_grid(
            prefix="us_ike",
            series="Eisenhower Dollar",
            denomination="$1",
            preset="ike_cu_ni",
            years=[1971, 1972, 1973, 1974, 1976, 1977, 1978],
            mints=["", "D", "S"],
            preset_for_year=lambda y, m: "ike_40" if (m == "S" and y in {1971, 1972, 1973, 1974, 1976}) else "ike_cu_ni",
            extra_fn=lambda y, m: {"silver_clad_collector": (m == "S" and y in {1971, 1972, 1973, 1974, 1976})},
            source=SOURCE,
        )
    )
    # SBA
    rows.extend(
        year_mint_grid(
            prefix="us_sba",
            series="Susan B. Anthony Dollar",
            denomination="$1",
            preset="dollar_clad",
            years=[1979, 1980, 1981, 1999],
            mints=["", "D", "S", "P"],
            skip={(y, "P") for y in (1979, 1980, 1981)},
            source=SOURCE,
        )
    )
    # Sacagawea / Native American
    rows.extend(
        year_mint_grid(
            prefix="us_sac",
            series="Sacagawea Dollar",
            denomination="$1",
            preset="dollar_manganese",
            years=range(2000, 2027),
            mints=["P", "D", "S"],
            extra_fn=lambda y, m: {"native_american_reverse": y >= 2009},
            source=SOURCE,
        )
    )
    # Presidential $1 2007-2016 + 2020+
    presidents = [
        "Washington", "Adams", "Jefferson", "Madison", "Monroe", "JQAdams", "Jackson", "VanBuren",
        "Harrison", "Tyler", "Polk", "Taylor", "Fillmore", "Pierce", "Buchanan", "Lincoln",
        "AJohnson", "Grant", "Hayes", "Garfield", "Arthur", "Cleveland1", "HarrisonB", "Cleveland2",
        "McKinley", "TRoosevelt", "Taft", "Wilson", "Harding", "Coolidge", "Hoover", "FDR",
        "Truman", "Eisenhower", "Kennedy", "LJohnson", "Nixon", "Ford", "Reagan",
    ]
    year = 2007
    idx = 0
    while idx < len(presidents) and year <= 2016:
        for _ in range(4):
            if idx >= len(presidents):
                break
            name = presidents[idx]
            for m in ["P", "D", "S"]:
                pres_kw = [
                    f"{year}-{m} {name.upper()} PRESIDENTIAL DOLLAR",
                    f"{year} {name.upper()} PRESIDENTIAL DOLLAR",
                ]
                if name == "Washington":
                    pres_kw.append(f"{year}-{m} GEORGE WASHINGTON PRESIDENTIAL DOLLAR")
                rows.append(
                    row(
                        ref_key=f"us_pres_{year}_{name.lower()}_{m.lower()}",
                        title=f"{year}-{m} Presidential Dollar — {name}",
                        country="United States",
                        series="Presidential Dollar",
                        denomination="$1",
                        preset="dollar_manganese",
                        year=year,
                        mint=m,
                        source=SOURCE,
                        extra={"president": name},
                        keywords=pres_kw,
                    )
                )
            idx += 1
        year += 1
    return rows


STATE_QUARTERS = [
    ("DE", "Delaware", 1999), ("PA", "Pennsylvania", 1999), ("NJ", "New Jersey", 1999),
    ("GA", "Georgia", 1999), ("CT", "Connecticut", 1999),
    ("MA", "Massachusetts", 2000), ("MD", "Maryland", 2000), ("SC", "South Carolina", 2000),
    ("NH", "New Hampshire", 2000), ("VA", "Virginia", 2000),
    ("NY", "New York", 2001), ("NC", "North Carolina", 2001), ("RI", "Rhode Island", 2001),
    ("VT", "Vermont", 2001), ("KY", "Kentucky", 2001),
    ("TN", "Tennessee", 2002), ("OH", "Ohio", 2002), ("LA", "Louisiana", 2002),
    ("IN", "Indiana", 2002), ("MS", "Mississippi", 2002),
    ("IL", "Illinois", 2003), ("AL", "Alabama", 2003), ("ME", "Maine", 2003),
    ("MO", "Missouri", 2003), ("AR", "Arkansas", 2003),
    ("MI", "Michigan", 2004), ("FL", "Florida", 2004), ("TX", "Texas", 2004),
    ("IA", "Iowa", 2004), ("WI", "Wisconsin", 2004),
    ("CA", "California", 2005), ("MN", "Minnesota", 2005), ("OR", "Oregon", 2005),
    ("KS", "Kansas", 2005), ("WV", "West Virginia", 2005),
    ("NV", "Nevada", 2006), ("NE", "Nebraska", 2006), ("CO", "Colorado", 2006),
    ("ND", "North Dakota", 2006), ("SD", "South Dakota", 2006),
    ("MT", "Montana", 2007), ("WA", "Washington", 2007), ("ID", "Idaho", 2007),
    ("WY", "Wyoming", 2007), ("UT", "Utah", 2007),
    ("OK", "Oklahoma", 2008), ("NM", "New Mexico", 2008), ("AZ", "Arizona", 2008),
    ("AK", "Alaska", 2008), ("HI", "Hawaii", 2008),
]


def us_state_atb_quarters() -> list[dict]:
    rows = []
    for code, name, year in STATE_QUARTERS:
        for m in ["P", "D", "S"]:
            rows.append(
                row(
                    ref_key=f"us_state_q_{code.lower()}_{year}_{m.lower()}",
                    title=f"{year}-{m} {name} State Quarter",
                    country="United States",
                    series="50 State Quarters",
                    denomination="25 Cents",
                    preset="quarterclad",
                    year=year,
                    mint=m,
                    source=SOURCE,
                    extra={"state": name, "state_code": code},
                    keywords=[f"{year}-{m} {name.upper()} STATE QUARTER", f"{year} {name.upper()} STATE QUARTER"],
                )
            )
    # DC and territories 2009
    for code, name in [
        ("DC", "District of Columbia"),
        ("PR", "Puerto Rico"),
        ("GU", "Guam"),
        ("AS", "American Samoa"),
        ("VI", "U.S. Virgin Islands"),
        ("MP", "Northern Mariana Islands"),
    ]:
        for m in ["P", "D", "S"]:
            rows.append(
                row(
                    ref_key=f"us_terr_q_{code.lower()}_2009_{m.lower()}",
                    title=f"2009-{m} {name} Quarter",
                    country="United States",
                    series="DC and U.S. Territories Quarters",
                    denomination="25 Cents",
                    preset="quarterclad",
                    year=2009,
                    mint=m,
                    source=SOURCE,
                    extra={"territory": name, "code": code},
                    keywords=[f"2009-{m} {name.upper()} QUARTER", f"2009 {name.upper()} QUARTER"],
                )
            )
    # ATB sample of all years 2010-2021 as type-per-year + note full park set INDEX
    for year in range(2010, 2022):
        for m in ["P", "D", "S"]:
            rows.append(
                row(
                    ref_key=f"us_atb_{year}_{m.lower()}",
                    title=f"{year}-{m} America the Beautiful Quarter",
                    country="United States",
                    series="America the Beautiful Quarters",
                    denomination="25 Cents",
                    preset="quarterclad",
                    year=year,
                    mint=m,
                    source=SOURCE,
                    extra={"program": "ATB", "designs_per_year": 1 if year == 2021 else 5},
                    keywords=[
                        f"{year}-{m} AMERICA THE BEAUTIFUL QUARTER",
                        f"{year} AMERICA THE BEAUTIFUL QUARTER",
                        f"{year}-{m} ATB QUARTER",
                    ],
                )
            )
    return rows


def us_age_years() -> list[dict]:
    rows = []
    for year in range(1986, 2027):
        for size, size_label, preset, denom in [
            ("1oz", "1 OZ", "gold_1oz", "$50"),
            ("1_2oz", "1/2 OZ", "gold_half", "$25"),
            ("1_4oz", "1/4 OZ", "gold_quarter", "$10"),
            ("1_10oz", "1/10 OZ", "gold_tenth", "$5"),
        ]:
            rows.append(
                row(
                    ref_key=f"us_age_{year}_{size}",
                    title=f"{year} American Gold Eagle {size.replace('_', '/')}",
                    country="United States",
                    series="American Gold Eagle",
                    denomination=denom,
                    preset=preset,
                    year=year,
                    item_kind="BULLION",
                    source=SOURCE,
                    mint_name="U.S. Mint (West Point)",
                    extra={"bullion": True, "size": size},
                    keywords=[f"{year} AMERICAN GOLD EAGLE {size_label}", f"{year} GOLD EAGLE {size_label}"],
                )
            )
    return rows


def us_constitutional() -> list[dict]:
    """Face-value multiplier reference rows (not coins)."""
    factors = [
        ("us_const_90_circ", "US 90% Circulated", "0.715", "US_90_CIRC", "dime90"),
        ("us_const_90_unc", "US 90% Uncirculated", "0.7234", "US_90_UNC", "dime90"),
        ("us_const_40_kennedy", "US 40% Kennedy", "0.295", "US_40_KENNEDY", "half40"),
        ("us_const_35_war", "US 35% War Nickel", "0.05626", "US_35_WAR_NICKEL", "war_nickel"),
        ("ca_const_80", "Canadian 80% Silver", "0.60", "CA_80_SILVER", "ca_dollar_80"),
    ]
    rows = []
    for ref, title, factor, code, pr in factors:
        rows.append(
            row(
                ref_key=ref,
                title=f"Constitutional silver factor — {title}",
                country="United States" if code.startswith("US") else "Canada",
                series="Constitutional Silver",
                denomination="$1 FV",
                preset=pr,
                item_kind="COIN",
                source=CURATED,
                extra={
                    "constitutional": True,
                    "factor_code": code,
                    "fine_oz_per_dollar_fv": factor,
                },
                keywords=[f"CONSTITUTIONAL {title.upper()}", f"JUNK SILVER {title.upper()}", code],
            )
        )
        rows[-1]["fine_troy_oz"] = factor
        rows[-1]["weight_value"] = factor
        rows[-1]["mintage"] = None
        rows[-1]["year_start"] = None
        rows[-1]["year_end"] = None
    return rows


# ---------------------------------------------------------------------------
# World packs
# ---------------------------------------------------------------------------


def world_bullion_years() -> list[dict]:
    rows = []
    # Canadian Silver Maple Leaf 1988+
    for year in range(1988, 2027):
        rows.append(
            row(
                ref_key=f"ca_maple_ag_{year}",
                title=f"{year} Canadian Silver Maple Leaf 1 oz",
                country="Canada",
                series="Canadian Silver Maple Leaf",
                denomination="$5",
                preset="ag_1oz999",
                year=year,
                item_kind="BULLION",
                source="ROYAL_CANADIAN_MINT",
                mint_name="Royal Canadian Mint",
                extra={"bullion": True, "radial_lines_from": 2014},
                keywords=[f"{year} CANADIAN SILVER MAPLE LEAF", f"{year} SILVER MAPLE LEAF"],
            )
        )
    for year in range(1979, 2027):
        rows.append(
            row(
                ref_key=f"ca_maple_au_{year}",
                title=f"{year} Canadian Gold Maple Leaf 1 oz",
                country="Canada",
                series="Canadian Gold Maple Leaf",
                denomination="$50",
                preset="au_1oz9999",
                year=year,
                item_kind="BULLION",
                source="ROYAL_CANADIAN_MINT",
                mint_name="Royal Canadian Mint",
                extra={"bullion": True},
                keywords=[f"{year} CANADIAN GOLD MAPLE LEAF", f"{year} GOLD MAPLE LEAF"],
            )
        )
    # Libertad
    for year in range(1982, 2027):
        rows.append(
            row(
                ref_key=f"mx_libertad_ag_{year}",
                title=f"{year} Mexican Libertad 1 oz Silver",
                country="Mexico",
                series="Mexican Libertad",
                denomination="1 Onza",
                preset="ag_1oz999_mx_old" if year <= 1995 else "ag_1oz999_mx",
                year=year,
                item_kind="BULLION",
                source="BANXICO",
                mint_name="Casa de Moneda de México",
                extra={"bullion": True},
                keywords=[f"{year} MEXICAN SILVER LIBERTAD", f"{year} SILVER LIBERTAD"],
            )
        )
    # Krugerrand
    for year in range(1967, 2027):
        rows.append(
            row(
                ref_key=f"za_krugerrand_{year}",
                title=f"{year} Krugerrand 1 oz Gold",
                country="South Africa",
                series="Krugerrand",
                denomination="1 oz",
                preset="krug_1oz",
                year=year,
                item_kind="BULLION",
                source="SA_MINT",
                mint_name="South African Mint",
                is_key=(year == 1967),
                mintage=50000 if year == 1967 else None,
                extra={"bullion": True},
                keywords=[f"{year} GOLD KRUGERRAND", f"{year} SOUTH AFRICAN KRUGERRAND"],
            )
        )
    # Britannia Ag/Au
    for year in range(1997, 2027):
        rows.append(
            row(
                ref_key=f"uk_britannia_ag_{year}",
                title=f"{year} Britannia 1 oz Silver",
                country="United Kingdom",
                series="Britannia Silver",
                denomination="£2",
                preset="ag_1oz958_brit" if year <= 2012 else "ag_1oz999_brit",
                year=year,
                item_kind="BULLION",
                source="ROYAL_MINT_UK",
                mint_name="The Royal Mint",
                extra={"bullion": True, "purity_note": "0.999 from 2013; earlier 0.958"},
                keywords=[f"{year} SILVER BRITANNIA", f"{year} BRITANNIA SILVER"],
            )
        )
    for year in range(1987, 2027):
        brit_au = row(
            ref_key=f"uk_britannia_au_{year}",
            title=f"{year} Britannia 1 oz Gold",
            country="United Kingdom",
            series="Britannia Gold",
            denomination="£100",
            preset="au_1oz9167_brit" if year <= 2012 else "au_1oz9999_brit",
            year=year,
            item_kind="BULLION",
            source="ROYAL_MINT_UK",
            mint_name="The Royal Mint",
            extra={"bullion": True},
            keywords=[f"{year} GOLD BRITANNIA", f"{year} BRITANNIA GOLD"],
        )
        if year == 2013:
            brit_au["diameter_mm"] = "38.61"
        rows.append(brit_au)
    # Vienna Philharmonic (silver launched 2008, 37mm smooth edge; gold launched 1989, 37mm)
    for year in range(2008, 2027):
        rows.append(
            row(
                ref_key=f"at_philharmonic_ag_{year}",
                title=f"{year} Austrian Philharmonic 1 oz Silver",
                country="Austria",
                series="Vienna Philharmonic Silver",
                denomination="1.50 Euro",
                preset="ag_1oz999_phil",
                year=year,
                item_kind="BULLION",
                source=CURATED,
                mint_name="Münze Österreich",
                extra={"bullion": True},
                keywords=[f"{year} AUSTRIAN SILVER PHILHARMONIC", f"{year} SILVER PHILHARMONIC"],
            )
        )
    for year in range(1989, 2027):
        rows.append(
            row(
                ref_key=f"at_philharmonic_au_{year}",
                title=f"{year} Austrian Philharmonic 1 oz Gold",
                country="Austria",
                series="Vienna Philharmonic Gold",
                denomination="100 Euro",
                preset="au_1oz9999_phil",
                year=year,
                item_kind="BULLION",
                source=CURATED,
                mint_name="Münze Österreich",
                extra={"bullion": True},
                keywords=[f"{year} AUSTRIAN GOLD PHILHARMONIC", f"{year} GOLD PHILHARMONIC"],
            )
        )
    return rows


def world_circulating_majors() -> list[dict]:
    rows = []
    # Canadian circulating silver dollars / 80% era type + keys
    for year in range(1935, 1968):
        rows.append(
            row(
                ref_key=f"ca_dollar_{year}",
                title=f"{year} Canadian Silver Dollar",
                country="Canada",
                series="Canadian Silver Dollar",
                denomination="$1",
                preset="ca_dollar_80",
                year=year,
                source="ROYAL_CANADIAN_MINT",
                mint_name="Royal Canadian Mint",
                is_key=year in {1947, 1948},
                mintage=18398 if year == 1948 else (21835 if year == 1947 else None),
                extra={"silver_80": True},
                keywords=[f"{year} CANADIAN SILVER DOLLAR", f"{year} CANADA SILVER DOLLAR"],
            )
        )
    # Canadian 10c / 25c / 50c 80% type rows (distinct physical specs per denomination)
    for series, denom, y0, y1, slug, pr in [
        ("Canadian 80% Dime", "10 Cents", 1920, 1967, "ca_dime80", "ca_dime_80"),
        ("Canadian 80% Quarter", "25 Cents", 1920, 1967, "ca_quarter80", "ca_quarter_80"),
        ("Canadian 80% Half", "50 Cents", 1920, 1967, "ca_half80", "ca_half_80"),
    ]:
        rows.append(
            row(
                ref_key=f"{slug}_type",
                title=f"{series} ({y0}-{y1})",
                country="Canada",
                series=series,
                denomination=denom,
                preset=pr,
                year=y0,
                year_end=y1,
                source="ROYAL_CANADIAN_MINT",
                extra={"type_row": True, "fine_oz_per_dollar_fv": "0.60"},
                keywords=[series.upper(), f"CANADA 80% {series.upper()}"],
            )
        )
    # UK predecimal silver type norms (distinct physical specs per denomination)
    for ref, title, series, denom, y0, y1, pr in [
        ("uk_shilling_925_type", "UK Shilling sterling type", "UK Shilling", "1 Shilling", 1816, 1946, "uk_shilling_925"),
        ("uk_florin_925_type", "UK Florin sterling type", "UK Florin", "2 Shillings", 1849, 1946, "uk_florin_925"),
        ("uk_halfcrown_925_type", "UK Halfcrown sterling type", "UK Halfcrown", "2s 6d", 1816, 1946, "uk_halfcrown_925"),
        ("uk_crown_925_type", "UK Crown sterling type", "UK Crown", "5 Shillings", 1818, 1902, "uk_crown_925"),
    ]:
        rows.append(
            row(
                ref_key=ref,
                title=title,
                country="United Kingdom",
                series=series,
                denomination=denom,
                preset=pr,
                year=y0,
                year_end=y1,
                source="ROYAL_MINT_UK",
                extra={"type_row": True, "cupronickel_from": 1947},
                keywords=[series.upper(), f"{series.upper()} STERLING"],
            )
        )
    # Modern UK £1 / £2 type
    for year in range(1983, 2017):
        rows.append(
            row(
                ref_key=f"uk_pound_{year}",
                title=f"{year} UK Round Pound",
                country="United Kingdom",
                series="UK One Pound",
                denomination="£1",
                preset="dollar_clad",
                year=year,
                source="ROYAL_MINT_UK",
                extra={"round_pound": True},
                keywords=[f"{year} UK ONE POUND", f"{year} UK ROUND POUND"],
            )
        )
    for year in range(2017, 2027):
        rows.append(
            row(
                ref_key=f"uk_pound_12side_{year}",
                title=f"{year} UK 12-sided Pound",
                country="United Kingdom",
                series="UK One Pound",
                denomination="£1",
                preset="dollar_clad",
                year=year,
                source="ROYAL_MINT_UK",
                extra={"bimetallic": True, "sides": 12},
                keywords=[f"{year} UK 12-SIDED POUND", f"{year} UK ONE POUND 12-SIDED"],
            )
        )
    for year in range(1997, 2027):
        rows.append(
            row(
                ref_key=f"uk_2pound_{year}",
                title=f"{year} UK Two Pound",
                country="United Kingdom",
                series="UK Two Pound",
                denomination="£2",
                preset="uk_2pound_bi",
                year=year,
                source="ROYAL_MINT_UK",
                extra={"bimetallic": True},
                keywords=[f"{year} UK TWO POUND"],
            )
        )
    # Mexican circulating silver types (1920-1945 0.720 fine silver peso)
    mx_peso = row(
        ref_key="mx_peso_silver_type",
        title="Mexican silver peso circulating types",
        country="Mexico",
        series="Mexican Silver Peso",
        denomination="1 Peso",
        preset="ag_1oz999_mx",
        year=1920,
        year_end=1945,
        source="BANXICO",
        extra={"type_row": True},
        keywords=["MEXICAN SILVER PESO", "MEXICO 0.720 PESO"],
    )
    mx_peso.update(
        dict(
            purity="0.720000",
            weight_value="0.385800",
            fine_troy_oz="0.385800",
            gross_weight_grams="16.6667",
            diameter_mm="34.00",
            composition="72% Silver, 28% Copper",
        )
    )
    rows.append(mx_peso)
    return rows


GURU_PACKS = {
    "numismatics/us_lincoln_memorial_shield.json": ("us_coins", "CORE", "Lincoln Memorial 1959-2008, Shield 2010+, 2009 bicentennial", us_lincoln_memorial_shield),
    "numismatics/us_jefferson_nickels.json": ("us_coins", "CORE", "Jefferson nickels including war nickels", us_jefferson_nickels),
    "numismatics/us_indian_head_cents.json": ("us_coins", "CORE", "Indian Head cents 1859-1909", us_indian_head_cents),
    "numismatics/us_barber.json": ("us_coins", "CORE", "Barber dimes, quarters, and halves", us_barber),
    "numismatics/us_seated_majors.json": ("us_coins", "CORE", "Seated Liberty type rows and key dates", us_seated_majors),
    "numismatics/us_modern_dollars.json": ("us_coins", "CORE", "Ike, SBA, Sacagawea, Presidential dollars", us_modern_dollars),
    "numismatics/us_state_atb_quarters.json": ("us_coins", "CORE", "50 State, Territories, and ATB quarters", us_state_atb_quarters),
    "numismatics/us_age_years.json": ("bullion", "CORE", "American Gold Eagle sizes by year", us_age_years),
    "numismatics/us_constitutional.json": ("bullion", "CORE", "Constitutional silver FV multipliers", us_constitutional),
    "numismatics/world_bullion_years.json": ("bullion", "CORE", "Maple, Libertad, Krugerrand, Britannia, Philharmonic years", world_bullion_years),
    "numismatics/world_circulating_majors.json": ("us_coins", "EXTENDED", "CA/UK/MX circulating majors", world_circulating_majors),
}


def main() -> None:
    manifest_path = ROOT / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    existing_files = {p["file"] for p in manifest.get("packs", [])}

    new_entries = []
    total = 0
    for rel, (domain, tier, summary, builder) in GURU_PACKS.items():
        rows = builder()
        # validate sources
        for r in rows:
            if r.get("source_name") not in ALLOWED:
                raise SystemExit(f"Bad source {r.get('source_name')} on {r.get('ref_key')}")
        dump(ROOT / rel, rows)
        total += len(rows)
        entry = {
            "file": rel,
            "domain": domain,
            "tier": tier,
            "record_model": "StaticNumismaticSpec",
            "row_count": len(rows),
            "summary": summary,
        }
        new_entries.append(entry)
        print(f"{len(rows):6d}  {rel}")

    # Rebuild manifest: keep classic packs, replace/add guru packs
    kept = [p for p in manifest.get("packs", []) if p["file"] not in GURU_PACKS]
    manifest["packs"] = kept + new_entries
    sources = set(manifest.get("source_names") or [])
    sources |= ALLOWED
    manifest["source_names"] = sorted(sources)
    manifest["description"] = (
        "Versioned Stacker Stash static reference packs (classic CORE + guru extension). "
        "Upsert by ref_key."
    )
    dump(manifest_path, manifest)
    print(f"{total:6d}  GURU EXTENSION TOTAL ({len(new_entries)} packs)")
    print(f"manifest packs now: {len(manifest['packs'])}")


if __name__ == "__main__":
    main()
