#!/usr/bin/env python3
"""Generate versioned static-reference fixture packs.

Run from the repo root:

    python backend/apps/catalog/fixtures/reference/packs/_generate_packs.py

Mintage figures are U.S. Mint production counts (business strikes, proofs called
out separately). Rows whose figure is an estimate or a reconciled sales total
use source_name STACKER_STASH_CURATED. This script does not load Django.
"""

from __future__ import annotations

import csv
import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REFERENCE = ROOT.parent
SOURCE = "US_MINT_PUBLISHED"
CURATED = "STACKER_STASH_CURATED"
SEED = "STATIC_SEED"
ALLOWED_SOURCES = {SOURCE, CURATED, SEED}

MINT_NAMES = {
    "": "U.S. Mint (Philadelphia)",
    "P": "U.S. Mint (Philadelphia)",
    "D": "U.S. Mint (Denver)",
    "S": "U.S. Mint (San Francisco)",
    "O": "U.S. Mint (New Orleans)",
    "CC": "U.S. Mint (Carson City)",
    "W": "U.S. Mint (West Point)",
}

KIND_WORD = {
    "T1": "Type 1",
    "T2": "Type 2",
    "OBV": "Obverse Mint Mark",
    "REV": "Reverse Mint Mark",
}
KIND_SLUG = {"T1": "type1", "T2": "type2", "OBV": "obverse", "REV": "reverse"}


def D(value: str, places: str) -> str:
    return f"{Decimal(value).quantize(Decimal(places), rounding=ROUND_HALF_UP)}"


def fine_from_grams(grams: str, purity: str) -> str:
    oz = (Decimal(grams) * Decimal(purity)) / Decimal("31.1034768")
    return f"{oz.quantize(Decimal('0.000001'), rounding=ROUND_HALF_UP)}"


PRESETS = {
    "dollar90": dict(
        metal_type="SILVER",
        purity="0.900000",
        weight_value="0.773440",
        weight_unit="OZ_T",
        fine_troy_oz="0.773440",
        gross_weight_grams="26.7300",
        diameter_mm="38.10",
        thickness_mm="2.40",
        edge_type="Reeded",
        composition="90% Silver, 10% Copper",
    ),
    "dollar999": dict(
        metal_type="SILVER",
        purity="0.999000",
        weight_value=fine_from_grams("26.73", "0.999"),
        weight_unit="OZ_T",
        fine_troy_oz=fine_from_grams("26.73", "0.999"),
        gross_weight_grams="26.7300",
        diameter_mm="38.10",
        thickness_mm="2.40",
        edge_type="Reeded",
        composition="99.9% Silver",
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
    "half40": dict(
        metal_type="SILVER",
        purity="0.400000",
        weight_value="0.147920",
        weight_unit="OZ_T",
        fine_troy_oz="0.147920",
        gross_weight_grams="11.5000",
        diameter_mm="30.60",
        thickness_mm="2.15",
        edge_type="Reeded",
        composition="40% Silver clad (net 0.14792 troy oz fine silver)",
    ),
    "halfclad": dict(
        metal_type="CLAD",
        purity="0.000000",
        weight_value="0.000000",
        weight_unit="OZ_T",
        fine_troy_oz="0.000000",
        gross_weight_grams="11.3400",
        diameter_mm="30.60",
        thickness_mm="2.15",
        edge_type="Reeded",
        composition="Copper-nickel clad (75% copper, 25% nickel outer layers)",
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
    "dimeclad": dict(
        metal_type="CLAD",
        purity="0.000000",
        weight_value="0.000000",
        weight_unit="OZ_T",
        fine_troy_oz="0.000000",
        gross_weight_grams="2.2680",
        diameter_mm="17.90",
        thickness_mm="1.35",
        edge_type="Reeded",
        composition="Copper-nickel clad",
    ),
    "cent": dict(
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
    "centsteel": dict(
        metal_type="STEEL",
        purity="0.000000",
        weight_value="0.086810",
        weight_unit="OZ_T",
        fine_troy_oz="0.000000",
        gross_weight_grams="2.7000",
        diameter_mm="19.05",
        thickness_mm="1.52",
        edge_type="Plain",
        composition="Zinc-coated steel",
    ),
    "centzinc": dict(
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
    "ase": dict(
        metal_type="SILVER",
        purity="0.999000",
        weight_value="1.000000",
        weight_unit="OZ_T",
        fine_troy_oz="1.000000",
        gross_weight_grams="31.1030",
        diameter_mm="40.60",
        thickness_mm="2.98",
        edge_type="Reeded",
        composition="99.9% Silver",
    ),
}


def parse_table(text: str) -> list[dict]:
    rows = []
    for raw in text.strip().splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split(",")]
        while len(parts) < 6:
            parts.append("")
        year_s, mint_token, mintage_s, tier, proof_s, flag_s = parts[:6]
        mint, kind = split_mint(mint_token)
        flags = {f for f in flag_s.split("|") if f}
        rows.append(
            {
                "year": int(year_s),
                "mint": mint,
                "kind": kind,
                "mintage": int(mintage_s) if mintage_s else None,
                "tier": tier or None,
                "proof": int(proof_s) if proof_s else None,
                "flags": flags,
            }
        )
    return rows


def split_mint(token: str) -> tuple[str, str]:
    if not token:
        return "", ""
    if "-" in token:
        mint, kind = token.split("-", 1)
        return mint, kind
    if token in KIND_WORD:
        return "", token
    return token, ""


def keywords_for(year: int, mint: str, *labels: str) -> list[str]:
    mark = f"-{mint}" if mint else ""
    spaced = f"{year} {mint}" if mint else str(year)
    out: list[str] = []
    for label in labels:
        out.append(f"{year}{mark} {label}".upper())
        if mint:
            out.append(f"{spaced} {label}".upper())
    seen: set[str] = set()
    result = []
    for item in out:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def ref_for(prefix: str, year: int, mint: str, kind: str, extra_slug: str = "") -> str:
    parts = [prefix, str(year)]
    if mint:
        parts.append(mint.lower())
    if kind:
        parts.append(KIND_SLUG[kind])
    if extra_slug:
        parts.append(extra_slug)
    return "_".join(parts)


def issue_title(year: int, mint: str, kind: str, series: str, flags: set[str]) -> str:
    mark = f"-{mint}" if mint else ""
    bits = [f"{year}{mark}"]
    if kind:
        bits.append(KIND_WORD[kind])
    if "DESTROYED" in flags:
        bits.append("(struck and melted)")
    if "PROOF" in flags:
        bits.append("Proof")
    bits.append(series)
    return " ".join(bits)


def coin(
    *,
    prefix: str,
    series: str,
    denomination: str,
    preset: str,
    issue: dict,
    source: str = SOURCE,
    item_kind: str = "COIN",
    extra: dict | None = None,
    catalog: dict | None = None,
    keyword_labels: tuple[str, ...] = (),
    secondary: list[str] | None = None,
    mint_name: str | None = None,
    valid_marks: list[str] | None = None,
) -> dict:
    year = issue["year"]
    mint = issue["mint"]
    kind = issue["kind"]
    flags = set(issue["flags"])
    tier = issue["tier"]
    spec = dict(PRESETS[preset])
    extra_specs = dict(extra or {})
    if issue["proof"] is not None:
        extra_specs["proof_mintage"] = issue["proof"]
    if tier == "KEY":
        extra_specs["key_tier"] = "KEY_DATE"
    elif tier == "SEMI":
        extra_specs["key_tier"] = "SEMI_KEY"
    if "PROOF_ONLY" in flags:
        extra_specs["proof_only"] = True
        extra_specs["circulation_strike_note"] = (
            "Mint records have been cited for 12,000 1895 Philadelphia circulation "
            "strikes. None are confirmed. The collectible 1895 Philadelphia dollar is the proof."
        )
    if "COND" in flags:
        extra_specs["key_reason"] = "Condition rarity: common in low grades, scarce in Mint State."
    if "BAGS" in flags:
        extra_specs["survival_note"] = (
            "Many survived in Treasury bags, so Mint State coins are more available than the mintage suggests."
        )
    if "DESTROYED" in flags:
        extra_specs["all_destroyed"] = True
        extra_specs["match_policy"] = "Not a surviving issue. The entire production was melted."
    if "BUGS" in flags:
        extra_specs.setdefault("varieties", []).append(
            "Bugs Bunny clash: Franklin's mouth shows a die-clash fang from the eagle reverse."
        )
    if "CF" in flags:
        extra_specs["counterfeit_target"] = True
    row = {
        "ref_key": ref_for(prefix, year, mint, kind),
        "item_kind": item_kind,
        "title": issue_title(year, mint, kind, series, flags),
        "country": "United States",
        "series": series,
        "denomination": denomination,
        "year_start": year,
        "year_end": year,
        "mint_or_refiner": mint_name or MINT_NAMES[mint],
        "valid_mint_marks": valid_marks if valid_marks is not None else ([mint] if mint else [""]),
        "mintage": issue["mintage"],
        "is_key_date": tier in {"KEY", "SEMI"},
        "is_high_counterfeit_risk": "CF" in flags,
        "catalog_numbers": dict(catalog or {}),
        "keywords": keywords_for(year, mint, *(keyword_labels or (series,))),
        "secondary_keywords": list(secondary or [series.upper()]),
        "extra_specs": extra_specs,
        "sync_tier": "STATIC",
        "source_name": source,
    }
    row.update(spec)
    # spec update would overwrite row fields if names collided; presets only hold physical keys.
    return row


def _union_labels(existing, incoming) -> list:
    merged = []
    for item in list(existing or []) + list(incoming or []):
        if item not in merged:
            merged.append(item)
    return merged


def apply_root_catalog(row: dict, root_by_key: dict) -> dict:
    """Keep identity fields from the root demo row so an upsert of the same ref_key stays compatible."""
    prior = root_by_key.get(row["ref_key"])
    if not prior:
        return row
    if prior.get("title"):
        row["title"] = prior["title"]
    if prior.get("composition"):
        row["composition"] = prior["composition"]
    if prior.get("catalog_numbers"):
        merged = dict(prior["catalog_numbers"])
        merged.update(row["catalog_numbers"])
        row["catalog_numbers"] = merged
    row["keywords"] = _union_labels(prior.get("keywords"), row.get("keywords"))
    row["secondary_keywords"] = _union_labels(prior.get("secondary_keywords"), row.get("secondary_keywords"))
    extra = dict(prior.get("extra_specs") or {})
    extra.update(row.get("extra_specs") or {})
    diagnostics = (prior.get("extra_specs") or {}).get("diagnostics")
    if diagnostics:
        extra["diagnostics"] = diagnostics
    row["extra_specs"] = extra
    return row


def from_table(text, **kwargs) -> list[dict]:
    root = kwargs.pop("root_by_key", {})
    rows = []
    for issue in parse_table(text):
        preset = kwargs["preset"]
        if "FINE999" in issue["flags"]:
            preset = "dollar999"
        if "AG40" in issue["flags"]:
            preset = "half40"
        if "COMP90" in issue["flags"]:
            preset = "half90"
        built = coin(issue=issue, preset=preset, **{k: v for k, v in kwargs.items() if k != "preset"})
        rows.append(apply_root_catalog(built, root))
    return rows


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Date / mint tables. Columns: year, mint, mintage, tier, proof, flags
# Mint tokens: blank Philadelphia, D/S/O/CC/W, or KIND / MINT-KIND
# (T1, T2, OBV, REV).
# ---------------------------------------------------------------------------

MORGAN = """
1878,,10508800,,,
1878,S,9774000,,,
1878,CC,2212000,,,
1879,,14806000,,1100,
1879,S,9110000,,,
1879,O,2887000,,,
1879,CC,756000,SEMI,,
1880,,12600000,,1355,
1880,S,8900000,,,
1880,O,5305000,,,
1880,CC,591000,SEMI,,
1881,,9162991,,984,
1881,S,12760000,,,
1881,O,5708000,,,
1881,CC,296000,KEY,,
1882,,11100000,,1100,
1882,S,9250000,,,
1882,O,6090000,,,
1882,CC,1133000,,,
1883,,12290000,,1039,
1883,S,6250000,,,
1883,O,8725000,,,
1883,CC,1204000,,,
1884,,14070000,,875,
1884,S,3200000,SEMI,,COND|CF
1884,O,9730000,,,
1884,CC,1136000,,,
1885,,17786837,,930,
1885,S,1497000,,,
1885,O,9185000,,,
1885,CC,228000,KEY,,BAGS
1886,,19963000,,886,
1886,S,750000,SEMI,,
1886,O,10710000,SEMI,,COND
1887,,20290000,,710,
1887,S,1771000,,,
1887,O,11550000,,,
1888,,19183000,,833,
1888,S,657000,SEMI,,
1888,O,12150000,,,
1889,,21726000,,811,
1889,S,700000,SEMI,,
1889,O,11875000,,,
1889,CC,350000,KEY,,CF
1890,,16802000,,590,
1890,S,8230373,,,
1890,O,10701000,,,
1890,CC,2309041,,,
1891,,8693556,,650,
1891,S,5296000,,,
1891,O,7954529,,,
1891,CC,1618000,,,
1892,,1036000,SEMI,1245,
1892,S,1200000,SEMI,,COND
1892,O,2744000,,,
1892,CC,1352000,SEMI,,
1893,,378000,KEY,792,
1893,S,100000,KEY,,CF
1893,O,300000,KEY,,
1893,CC,677000,KEY,,CF
1894,,110000,KEY,972,CF
1894,S,1260000,,,
1894,O,1723000,,,
1895,,880,KEY,880,PROOF_ONLY|CF
1895,S,400000,SEMI,,
1895,O,450000,SEMI,,
1896,,9976000,,762,
1896,S,5000000,,,
1896,O,4900000,,,
1897,,2822000,,731,
1897,S,5825000,,,
1897,O,4004000,,,
1898,,5884000,,735,
1898,S,4102000,,,
1898,O,4440000,,,
1899,,330000,SEMI,846,
1899,S,2562000,,,
1899,O,12290000,,,
1900,,8830000,,912,
1900,S,3540000,,,
1900,O,12590000,,,
1901,,6962000,SEMI,813,COND|CF
1901,S,2284000,,,
1901,O,13320000,,,
1902,,7994000,,777,
1902,S,1530000,,,
1902,O,8636000,,,
1903,,4652000,,755,
1903,S,1241000,SEMI,,COND
1903,O,4450000,,,
1904,,2788000,,650,
1904,S,2304000,SEMI,,COND
1904,O,3720000,,,
1921,,44690000,,,
1921,D,20345000,,,
1921,S,21695000,,,
"""

PEACE = """
1921,,1006473,KEY,,HR
1922,,51737000,,,
1922,D,15063000,,,
1922,S,17475000,,,
1923,,30800000,,,
1923,D,6811000,,,
1923,S,19020000,,,
1924,,11811000,,,
1924,S,1728000,,,
1925,,10198000,,,
1925,S,1610000,,,
1926,,1939000,,,
1926,D,2348700,,,
1926,S,6980000,,,
1927,,848000,SEMI,,
1927,D,1268900,,,
1927,S,866000,SEMI,,
1928,,360649,KEY,,
1928,S,1632000,,,
1934,,954057,SEMI,,
1934,D,1569500,,,
1934,S,1011000,KEY,,COND
1935,,1576000,,,
1935,S,1964000,,,
1964,D,316106,,,DESTROYED
2021,,200000,,,FINE999
"""

MERCURY = """
1916,,22180080,,,
1916,D,264000,KEY,,CF
1916,S,10450000,,,
1917,,55230000,,,
1917,D,9402000,,,
1917,S,27330000,,,
1918,,26680000,,,
1918,D,22674800,,,
1918,S,19300000,,,
1919,,35740000,,,
1919,D,9939000,,,
1919,S,8850000,,,
1920,,59030000,,,
1920,D,19171000,,,
1920,S,13820000,,,
1921,,1230000,SEMI,,
1921,D,1080000,SEMI,,
1923,,50130000,,,
1923,S,6440000,,,
1924,,24010000,,,
1924,D,6810000,,,
1924,S,7120000,,,
1925,,25610000,,,
1925,D,5117000,,,
1925,S,5850000,,,
1926,,32160000,,,
1926,D,6828000,,,
1926,S,1520000,SEMI,,
1927,,28080000,,,
1927,D,4812000,,,
1927,S,4770000,,,
1928,,19480000,,,
1928,D,4161000,,,
1928,S,7400000,,,
1929,,25970000,,,
1929,D,5034000,,,
1929,S,4730000,,,
1930,,6770000,,,
1930,S,1843000,SEMI,,
1931,,3150000,,,
1931,D,1260000,SEMI,,
1931,S,1800000,SEMI,,
1934,,24080000,,,
1934,D,6772000,,,
1935,,58830000,,,
1935,D,10477000,,,
1935,S,15840000,,,
1936,,87500000,,4130,
1936,D,16132000,,,
1936,S,9210000,,,
1937,,56860000,,5756,
1937,D,14146000,,,
1937,S,9740000,,,
1938,,22190000,,8728,
1938,D,5537000,,,
1938,S,8090000,,,
1939,,67740000,,9321,
1939,D,24394000,,,
1939,S,10540000,,,
1940,,65350000,,,
1940,D,21198000,,,
1940,S,21560000,,,
1941,,175090000,,,
1941,D,45634000,,,
1941,S,43090000,,,
1942,,205410000,,,
1942,D,60740000,,,
1942,S,49300000,,,
1943,,191710000,,,
1943,D,71949000,,,
1943,S,60400000,,,
1944,,231410000,,,
1944,D,62224000,,,
1944,S,49490000,,,
1945,,159130000,,,
1945,D,40245000,,,
1945,S,41290000,,,
"""

BUFFALO = """
1913,T1,30993520,,,
1913,D-T1,5337000,,,
1913,S-T1,2105000,,,
1913,T2,29858700,,,
1913,D-T2,4156000,,,
1913,S-T2,1209000,KEY,,CF
1914,,20665738,,,
1914,D,3912000,SEMI,,
1914,S,3470000,,,
1915,,20987270,,,
1915,D,7569500,,,
1915,S,1505000,SEMI,,
1916,,63498066,,,
1916,D,13333000,,,
1916,S,11860000,,,
1917,,51424029,,,
1917,D,9910800,,,
1917,S,4193000,,,
1918,,32086314,,,
1918,D,8362000,,,
1918,S,4882000,,,
1919,,60868000,,,
1919,D,8006000,,,
1919,S,7521000,,,
1920,,63093000,,,
1920,D,9418000,,,
1920,S,9689000,,,
1921,,10663000,,,
1921,S,1557000,SEMI,,
1923,,35715000,,,
1923,S,6142000,,,
1924,,21620000,,,
1924,D,5258000,,,
1924,S,1437000,SEMI,,
1925,,35565100,,,
1925,D,4450000,,,
1925,S,6256000,,,
1926,,44693000,,,
1926,D,5638000,,,
1926,S,970000,KEY,,
1927,,37981000,,,
1927,D,5730000,,,
1927,S,3430000,,,
1928,,23411000,,,
1928,D,6436000,,,
1928,S,6936000,,,
1929,,36446000,,,
1929,D,8370000,,,
1929,S,7754000,,,
1930,,22849000,,,
1930,S,5435000,,,
1931,S,1200000,SEMI,,
1934,,20213003,,,
1934,D,7480000,,,
1935,,58264000,,,
1935,D,12092000,,,
1935,S,10300000,,,
1936,,118997000,,4420,
1936,D,24814000,,,
1936,S,14930000,,,
1937,,79480000,,5769,
1937,D,17826000,,,
1937,S,5635000,,,
1938,D,7020000,,,
"""

WALKING = """
1916,,608000,KEY,,
1916,D,1014400,SEMI,,
1916,S,508000,KEY,,CF
1917,,12292000,,,
1917,D-OBV,765400,SEMI,,
1917,S-OBV,952000,SEMI,,
1917,D-REV,1940000,,,
1917,S-REV,5554000,,,
1918,,6634000,,,
1918,D,3853040,,,
1918,S,10282000,,,
1919,,962000,SEMI,,
1919,D,1165000,SEMI,,
1919,S,1552000,SEMI,,
1920,,6372000,,,
1920,D,1551000,SEMI,,
1920,S,4624000,,,
1921,,246000,KEY,,
1921,D,208000,KEY,,CF
1921,S,548000,KEY,,
1923,S,2178000,,,
1927,S,2392000,,,
1928,S,1940000,,,
1929,D,1001200,SEMI,,
1929,S,1902000,,,
1933,S,1786000,SEMI,,
1934,,6964000,,,
1934,D,2361400,,,
1934,S,3652000,,,
1935,,9162000,,,
1935,D,3003800,,,
1935,S,3854000,,,
1936,,12614000,,3901,
1936,D,4252400,,,
1936,S,3884000,,,
1937,,9522000,,5728,
1937,D,1676000,,,
1937,S,2090000,,,
1938,,4110000,,8152,
1938,D,491600,KEY,,CF
1939,,6812000,,8808,
1939,D,4267800,,,
1939,S,2552000,,,
1940,,9156000,,11279,
1940,S,4550000,,,
1941,,24192000,,15412,
1941,D,11248400,,,
1941,S,8098000,,,
1942,,47818000,,21120,
1942,D,10973800,,,
1942,S,12708000,,,
1943,,53190000,,,
1943,D,11346000,,,
1943,S,13450000,,,
1944,,28206000,,,
1944,D,9769000,,,
1944,S,8904000,,,
1945,,31502000,,,
1945,D,9966800,,,
1945,S,10156000,,,
1946,,12118000,,,
1946,D,2151000,,,
1946,S,3724000,,,
1947,,4094000,,,
1947,D,3900600,,,
"""

FRANKLIN = """
1948,,3006814,SEMI,,
1948,D,4028600,,,
1949,,5614000,,,
1949,D,4120600,,,
1949,S,3744000,KEY,,
1950,,7742123,,51386,
1950,D,8031600,,,
1951,,16802102,,57500,
1951,D,9475200,,,
1951,S,13696000,,,
1952,,21192093,,81980,
1952,D,25395600,,,
1952,S,5526000,,,
1953,,2668120,SEMI,128800,
1953,D,20900400,,,
1953,S,4148000,,,
1954,,13188203,,233300,
1954,D,25445580,,,
1954,S,4993400,,,
1955,,2498181,SEMI,378200,BUGS
1956,,4032000,,669384,
1957,,5114000,,1247952,
1957,D,19966850,,,
1958,,4042000,,875652,
1958,D,23962412,,,
1959,,6200000,,1149291,
1959,D,13053750,,,
1960,,6024000,,1691602,
1960,D,18215812,,,
1961,,8290000,,3028244,
1962,,9714000,,3218019,
1961,D,20276442,,,
1962,D,35473281,,,
1963,,22164000,,3075645,
1963,D,67069292,,,
"""

KENNEDY = """
1964,,273304004,,3950762,COMP90
1964,D,156205446,,,COMP90
1965,,65879366,,,AG40
1966,,108984932,,,AG40
1967,,295046978,,,AG40
1968,D,246951930,,,AG40
1968,S,3041506,,,PROOF|AG40
1969,D,129881800,,,AG40
1969,S,2934731,,,PROOF|AG40
1970,D,2150000,KEY,,CF|AG40
1970,S,2632810,,,PROOF|AG40
"""

WASHINGTON = """
1932,,5404000,,,
1932,D,436800,KEY,,CF
1932,S,408000,KEY,,CF
1934,,31912052,,,
1934,D,3527200,,,
1935,,32484000,,,
1935,D,5780000,,,
1935,S,5660000,,,
1936,,41300000,,3837,
1936,D,5374000,,,
1936,S,3828000,,,
1937,,19696000,,5542,
1937,D,7189600,,,
1937,S,1652000,SEMI,,
1938,,9472000,,8045,
1938,S,2832000,,,
1939,,33540000,,8795,
1939,D,7092000,,,
1939,S,2628000,,,
1940,,35704000,,11246,
1940,D,2797600,SEMI,,
1940,S,8244000,,,
1941,,79032000,,15287,
1941,D,16714800,,,
1941,S,16080000,,,
1942,,102096000,,21123,
1942,D,17487200,,,
1942,S,19384000,,,
1943,,99700000,,,
1943,D,16095600,,,
1943,S,21700000,,,
1944,,104956000,,,
1944,D,14600800,,,
1944,S,12560000,,,
1945,,74372000,,,
1945,D,12341600,,,
1945,S,17004001,,,
1946,,53436000,,,
1946,D,9072800,,,
1946,S,4204000,,,
1947,,22556000,,,
1947,D,15338400,,,
1947,S,5532000,,,
1948,,35196000,,,
1948,D,16766800,,,
1948,S,15960000,,,
1949,,9312000,,,
1949,D,10068400,,,
1950,,24920126,,51386,
1950,D,21075600,,,
1950,S,10284004,,,
1951,,43448102,,57500,
1951,D,35354800,,,
1951,S,9048000,,,
1952,,38780093,,81980,
1952,D,49795200,,,
1952,S,13707800,,,
1953,,18536120,,128800,
1953,D,56112400,,,
1953,S,14016000,,,
1954,,54412203,,233300,
1954,D,42305500,,,
1954,S,11834722,,,
1955,,18180181,,378200,
1955,D,3182400,SEMI,,
1956,,44144000,,669384,
1956,D,32334500,,,
1957,,46532000,,1247952,
1957,D,77924160,,,
1958,,6360000,,875652,
1958,D,78124900,,,
1959,,24384000,,1149291,
1959,D,62054232,,,
1960,,29164000,,1691602,
1960,D,63000324,,,
1961,,37036000,,3028244,
1961,D,83656928,,,
1962,,36156000,,3218019,
1962,D,127554756,,,
1963,,74316000,,3075645,
1963,D,135288184,,,
1964,,560390585,,3950762,
1964,D,704135528,,,
"""

SLQ = """
1916,T1,52000,KEY,,CF
1917,T1,8740000,,,
1917,D-T1,1509200,,,
1917,S-T1,1952000,,,
1917,T2,13880000,,,
1917,D-T2,6224400,,,
1917,S-T2,5552000,,,
1918,,14240000,,,
1918,D,7380800,,,
1918,S,11072000,,,
1919,,11324000,,,
1919,D,1944000,SEMI,,
1919,S,1836000,SEMI,,
1920,,27860000,,,
1920,D,3586400,,,
1920,S,6380000,,,
1921,,1916000,SEMI,,
1923,,9716000,,,
1923,S,1360000,SEMI,,
1924,,10920000,,,
1924,D,3112000,,,
1924,S,2860000,,,
1925,,12280000,,,
1926,,11316000,,,
1926,D,1716000,,,
1926,S,2700000,,,
1927,,11912000,,,
1927,D,976000,SEMI,,
1927,S,396000,KEY,,CF
1928,,6336000,,,
1928,D,1627600,,,
1928,S,2644000,,,
1929,,11140000,,,
1929,D,1358000,,,
1929,S,1764000,,,
1930,,5632000,,,
1930,S,1556000,,,
"""

ROOSEVELT = """
1946,,255250000,,,
1946,D,61043500,,,
1946,S,27900000,,,
1947,,121520000,,,
1947,D,46835000,,,
1947,S,34840000,,,
1948,,74950000,,,
1948,D,52841000,,,
1948,S,35520000,,,
1949,,30940000,,,
1949,D,26034000,,,
1949,S,13510000,SEMI,,
1950,,50181500,,,
1950,D,46803000,,,
1950,S,20440000,,,
1951,,102937602,,,
1951,D,56529000,,,
1951,S,31630000,,,
1952,,99122073,,,
1952,D,122100000,,,
1952,S,44419500,,,
1953,,53618920,,,
1953,D,136433000,,,
1953,S,39180000,,,
1954,,114243503,,,
1954,D,106397000,,,
1954,S,22860000,,,
1955,,12828381,SEMI,,
1955,D,13959000,,,
1955,S,18510000,,,
1956,,109309384,,,
1956,D,108015100,,,
1957,,161407952,,,
1957,D,113354330,,,
1958,,32785652,,,
1958,D,136564600,,,
1959,,86929291,,,
1959,D,164919790,,,
1960,,72081602,,,
1960,D,200160400,,,
1961,,96758244,,,
1961,D,209146550,,,
1962,,75668019,,,
1962,D,334948380,,,
1963,,126725645,,,
1963,D,421476530,,,
1964,,929360000,,3950762,
1964,D,1357517180,,,
"""


def annotate_series(rows: list[dict]) -> list[dict]:
    for row in rows:
        key = row["ref_key"]
        extra = row["extra_specs"]
        if key == "us_morgan_1878":
            extra["reverse_types"] = ["8 tailfeathers", "7 tailfeathers", "7/8 tailfeathers"]
            extra["mintage_note"] = (
                "10,508,800 is the combined 1878 Philadelphia business-strike total. "
                "The 8TF variety is a separate row and is not additional production."
            )
            extra["varieties"] = ["us_variety_morgan_1878_8tf"]
        if key in {"us_morgan_1921", "us_morgan_1921_d", "us_morgan_1921_s"}:
            extra["mintage_note"] = (
                "Morgan-only count. The 1921 Mint dollar totals mix Morgan and Peace production."
            )
        if key == "us_morgan_1893_s":
            extra.setdefault("key_tier", "KEY_DATE")
        if key == "us_peace_1921":
            extra["relief"] = "HIGH"
            extra["type_note"] = "Only high-relief circulation issue of the series."
        if key == "us_peace_1922":
            extra["relief"] = "LOW"
            extra["variety_note"] = "Circulation strikes are low relief. A few 1922 high-relief pieces exist."
        if key == "us_peace_2021":
            extra["design_note"] = (
                "2021 commemorative Peace dollar in .999 silver at the traditional 26.73 g gross weight. "
                "Further .999 Peace dollars were struck in later years."
            )
        if key == "us_peace_1964_d":
            extra["mintage_note"] = "316,106 coins were struck at Denver and then melted. None were released."
        if key in {"us_mercury_1942", "us_mercury_1942_d"}:
            extra["varieties"] = [
                "us_variety_mercury_1942_1" if key.endswith("1942") else "us_variety_mercury_1942_1_d"
            ]
        if key == "us_buffalo_1918_d":
            extra["varieties"] = ["us_variety_buffalo_1918_7_d"]
            extra["mintage_note"] = "Business-strike figure 8,362,000. Includes the 1918/7-D overdate."
        if key == "us_buffalo_1936_d":
            extra["varieties"] = ["1936-D 3-1/2 legs (die abrasion), not given its own row"]
        if key == "us_buffalo_1937_d":
            extra["varieties"] = ["us_variety_buffalo_1937_d_three_leg"]
        if key == "us_buffalo_1938_d":
            extra["varieties"] = ["us_variety_buffalo_1938_d_over_s"]
            extra["series_note"] = "Final Buffalo nickel. Struck only at Denver. 1938 Philadelphia and San Francisco nickels are Jeffersons."
        if key == "us_buffalo_1913_s_type2":
            extra["type_note"] = "Type 2 recessed FIVE CENTS. Lowest regular Buffalo mintage after the overdate and three-legged variety."
        if key.startswith("us_buffalo_1913_") and key.endswith("type1"):
            extra["type_note"] = "Type 1 raised mound, FIVE CENTS on the mound."
        if key.startswith("us_buffalo_1913_") and "type2" in key:
            extra.setdefault("type_note", "Type 2, FIVE CENTS in recess, line under the buffalo.")
        if key == "us_walking_1917":
            extra["mintmark_location"] = "Philadelphia coins have no mint mark. 1917 branch-mint coins exist with the mark on the obverse and, later, on the reverse."
        if key == "us_kennedy_1964":
            extra["composition_role"] = "Last 90% silver Kennedy half struck for circulation."
            extra["alternate_combined_figure"] = 277254766
            extra["mintage_note"] = (
                "Business strikes 273,304,004. Adding 3,950,762 proofs equals the often-quoted 277,254,766."
            )
        if key == "us_kennedy_1964_d":
            extra["composition_role"] = "90% silver."
        if key in {"us_washington_1932_d", "us_washington_1932_s"}:
            extra["series_keys"] = "1932-D and 1932-S are the two mintage keys of the silver Washington quarter."
        if key == "us_washington_1947_d":
            extra["alternate_published_mintage"] = 15388000
            extra["mintage_note"] = (
                "15,338,400 is the standard date-table figure. One compilation prints 15,388,000."
            )
        if key in {"us_washington_1964", "us_washington_1964_d"}:
            extra["mintage_note"] = "1964-dated silver quarters continued to be struck into 1966."
        if key == "us_slq_1918_s":
            extra["varieties"] = ["us_variety_slq_1918_7_s"]
        if key.startswith("us_slq_"):
            year = row["year_start"]
            if year <= 1917 and "type1" in key or key == "us_slq_1916_type1":
                extra["type_note"] = "Type 1 bare breast, no stars under the eagle."
            elif "type2" in key or (year >= 1917 and "type1" not in key):
                extra["type_note"] = "Type 2 chain mail and stars under the eagle."
            if year >= 1925:
                extra["date_style"] = "recessed"
            elif year <= 1924:
                extra["date_style"] = "pedestal"
            extra["strike_note"] = "Full Head is a strike designation, not a separate date or mint."
        if key == "us_roosevelt_1964":
            extra["mintage_basis"] = "coins_bearing_the_date"
            extra["proof_mintage"] = 3950762
            extra["alternate_calendar_1964_figure"] = 242720762
            extra["mintage_note"] = (
                "929,360,000 business strikes bearing the date, including pieces struck in 1965-1966. "
                "A 1964 calendar-year pamphlet cell is 242,720,762. "
                "933,310,762 dated coins including 3,950,762 proofs minus those proofs is 929,360,000."
            )
        if key == "us_roosevelt_1964_d":
            extra["mintage_basis"] = "coins_bearing_the_date"
            extra["alternate_calendar_1964_figure"] = 572154430
            extra["mintage_note"] = (
                "1,357,517,180 coins bearing the 1964-D date. A smaller calendar-year cell of 572,154,430 is also published."
            )
        if key == "us_franklin_1949_s":
            extra["key_reason"] = "Series key. Lowest San Francisco mintage and the toughest Franklin in Mint State."
        if "type1" in key and key.startswith("us_buffalo_1913"):
            extra["design_family"] = "FIVE CENTS on raised mound"
        if row["series"] == "Morgan Dollar" and row["year_start"] != 2021:
            extra.setdefault("designer", "George T. Morgan")
        if row["series"] == "Peace Dollar" and row["year_start"] not in {1964, 2021}:
            extra.setdefault("designer", "Anthony de Francisci")
            extra.setdefault("relief", "LOW" if row["year_start"] != 1921 else "HIGH")
    return rows


def morgan_modern() -> list[dict]:
    """2021 .999 silver Morgan dollars. Privy marks were struck at Philadelphia."""
    specs = []
    issues = [
        ("", "U.S. Mint (Philadelphia)", [""], "", 175000, False),
        ("D", "U.S. Mint (Denver)", ["D"], "", 175000, False),
        ("S", "U.S. Mint (San Francisco)", ["S"], "", 175000, False),
        ("CC", "U.S. Mint (Philadelphia)", ["CC"], "cc_privy", 175000, True),
        ("O", "U.S. Mint (Philadelphia)", ["O"], "o_privy", 175000, True),
    ]
    for mint, name, marks, slug, mintage, privy in issues:
        issue = {
            "year": 2021,
            "mint": "" if privy else mint,
            "kind": "",
            "mintage": mintage,
            "tier": None,
            "proof": None,
            "flags": {"FINE999"},
        }
        row = coin(
            prefix="us_morgan",
            series="Morgan Dollar",
            denomination="$1",
            preset="dollar999",
            issue=issue,
            keyword_labels=("MORGAN", "MORGAN DOLLAR"),
            secondary=["MORGAN", "2021 COMMEMORATIVE", "999 SILVER"],
            mint_name=name,
            valid_marks=marks,
        )
        if slug:
            row["ref_key"] = f"us_morgan_2021_{slug}"
            row["title"] = f"2021-{mint} Privy Morgan Silver Dollar"
        row["extra_specs"]["product_limit"] = 175000
        row["extra_specs"]["mintage_note"] = (
            "2021 Morgan dollar product authorization of 175,000 per finish/privy. "
            ".999 fine silver at the traditional 26.73 g gross weight."
        )
        if privy:
            row["extra_specs"]["privy_mark"] = mint
            row["extra_specs"]["struck_at"] = "Philadelphia"
            row["keywords"] = keywords_for(2021, mint, "MORGAN", "PRIVY MORGAN")
        specs.append(row)
    return specs


def clad_type_row(ref, title, series, denomination, preset, year_start, year_end, extra, keywords, secondary):
    issue = {
        "year": year_start,
        "mint": "",
        "kind": "",
        "mintage": None,
        "tier": None,
        "proof": None,
        "flags": set(),
    }
    row = coin(
        prefix="tmp",
        series=series,
        denomination=denomination,
        preset=preset,
        issue=issue,
        keyword_labels=tuple(keywords),
        secondary=secondary,
    )
    row["ref_key"] = ref
    row["title"] = title
    row["year_start"] = year_start
    row["year_end"] = year_end
    row["valid_mint_marks"] = ["P", "D", "S", ""]
    row["extra_specs"] = extra
    row["mintage"] = None
    return row


def lincoln_wheat(root_by_key: dict) -> list[dict]:
    path = ROOT / "_sources" / "lincoln_wheat_1909_1958.csv"
    keys = {
        ("1909", "S", "V.D.B."): ("KEY", True),
        ("1909", "S", ""): ("KEY", True),
        ("1914", "D", ""): ("KEY", True),
        ("1931", "S", ""): ("KEY", False),
        ("1924", "D", ""): ("SEMI", False),
        ("1922", "D", ""): ("SEMI", False),
        ("1911", "S", ""): ("SEMI", False),
        ("1912", "S", ""): ("SEMI", False),
        ("1914", "S", ""): ("SEMI", False),
        ("1926", "S", ""): ("SEMI", False),
        ("1931", "D", ""): ("SEMI", False),
    }
    rows = []
    with path.open(newline="", encoding="utf-8") as handle:
        for rec in csv.DictReader(handle):
            year = int(rec["year"])
            mint = "" if rec["mint_mark"] in {"", "none"} else rec["mint_mark"]
            variety = rec["variety"]
            tier, cf = keys.get((str(year), mint, variety), (None, False))
            steel = rec["metal"] == "steel" or year == 1943
            flags = {"CF"} if cf else set()
            issue = {
                "year": year,
                "mint": mint,
                "kind": "",
                "mintage": int(rec["struck_for_circulation"]),
                "tier": tier,
                "proof": None,
                "flags": flags,
            }
            row = coin(
                prefix="us_lincoln",
                series="Lincoln Wheat Cent",
                denomination="1 Cent",
                preset="centsteel" if steel else "cent",
                issue=issue,
                keyword_labels=("WHEAT CENT", "LINCOLN"),
                secondary=["WHEAT CENT", "LINCOLN CENT"],
            )
            if variety == "V.D.B.":
                slug = "s_vdb" if mint == "S" else "vdb"
                row["ref_key"] = f"us_lincoln_1909_{slug}" if mint else "us_lincoln_1909_vdb"
                if mint == "S":
                    row["ref_key"] = "us_lincoln_1909_s_vdb"
                row["title"] = f"1909{'-S' if mint else ''} VDB Lincoln Wheat Cent"
                row["keywords"] = [
                    f"1909{'-S' if mint else ''} VDB".upper(),
                    "1909 S VDB CENT" if mint else "1909 VDB CENT",
                    "WHEAT CENT",
                ]
                row["extra_specs"]["initials"] = "V.D.B. on the reverse rim"
                row["extra_specs"]["mintage_note"] = (
                    "Collector-standard split of the 1909 cent. The Mint did not publish VDB and non-VDB as separate lines."
                )
            if steel:
                row["title"] = f"{year}{'-' + mint if mint else ''} Lincoln Wheat Cent (zinc-coated steel)"
                row["extra_specs"]["magnetic"] = True
                row["extra_specs"]["varieties"] = [
                    {
                        "": "us_variety_lincoln_1943_copper",
                        "D": "us_variety_lincoln_1943_d_copper",
                        "S": "us_variety_lincoln_1943_s_copper",
                    }[mint]
                ]
                row["extra_specs"]["authentication"] = (
                    "Genuine 1943 cents are magnetic and weigh about 2.70 g. Replated steel cents are common. "
                    "A non-magnetic copper example is the off-metal variety."
                )
                row["is_high_counterfeit_risk"] = True
            if mint == "" and variety != "V.D.B." and not steel:
                row["extra_specs"]["mintage_basis"] = (
                    "Bureau of the Mint pamphlet figure from the wheat compilation (struck for circulation). "
                    "Some early Philadelphia pamphlet totals mix proofs with business strikes."
                )
            if year in {1944, 1945, 1946} and not steel:
                row["extra_specs"]["planchet_note"] = "Shell-case brass was used. The published spec remains 95% copper, 3.11 g."
            if row["ref_key"] == "us_lincoln_1922_d":
                row["extra_specs"]["varieties"] = ["us_variety_lincoln_1922_plain"]
                row["extra_specs"]["mintage_note"] = "No Philadelphia cents were struck in 1922. The plain (no D) cent is a Denver die variety."
            if row["ref_key"] == "us_lincoln_1955":
                row["extra_specs"]["varieties"] = ["us_variety_lincoln_1955_ddo"]
            if row["ref_key"] == "us_lincoln_1909_s_vdb":
                row["secondary_keywords"] = ["WHEAT CENT", "KEY DATE LINCOLN", "VDB"]
            rows.append(apply_root_catalog(row, root_by_key))
    return rows


def lincoln_memorial_hosts() -> list[dict]:
    hosts = [
        (1960, "", 586405000, None),
        (1960, "D", 1580884000, None),
        (1970, "S", 690560004, None),
        (1972, "", 2933255000, None),
    ]
    rows = []
    for year, mint, mintage, tier in hosts:
        issue = {
            "year": year,
            "mint": mint,
            "kind": "",
            "mintage": mintage,
            "tier": tier,
            "proof": None,
            "flags": set(),
        }
        row = coin(
            prefix="us_lincoln",
            series="Lincoln Memorial Cent",
            denomination="1 Cent",
            preset="cent",
            issue=issue,
            keyword_labels=("MEMORIAL CENT", "LINCOLN"),
            secondary=["MEMORIAL CENT", "LINCOLN CENT"],
        )
        row["extra_specs"]["role"] = "Host date for a major variety. Memorial cents are not expanded date-by-date in this pack."
        rows.append(row)
    rows[0]["extra_specs"]["varieties"] = ["us_variety_lincoln_1960_small_date"]
    rows[1]["extra_specs"]["varieties"] = ["us_variety_lincoln_1960_d_small_date"]
    rows[2]["extra_specs"]["varieties"] = ["us_variety_lincoln_1970_s_small_date"]
    rows[3]["extra_specs"]["varieties"] = ["us_variety_lincoln_1972_ddo"]
    copper = clad_type_row(
        "us_lincoln_memorial_copper",
        "Lincoln Memorial Cent (copper, 1959-1982)",
        "Lincoln Memorial Cent",
        "1 Cent",
        "cent",
        1959,
        1982,
        {
            "composition_note": "95% copper through 1981. 1982 was struck in both copper and copper-plated zinc.",
            "varieties": [
                "us_variety_lincoln_1960_small_date",
                "us_variety_lincoln_1960_d_small_date",
                "us_variety_lincoln_1970_s_small_date",
                "us_variety_lincoln_1972_ddo",
            ],
        },
        ("MEMORIAL CENT", "LINCOLN COPPER"),
        ["MEMORIAL CENT"],
    )
    zinc = clad_type_row(
        "us_lincoln_memorial_zinc",
        "Lincoln Memorial Cent (copper-plated zinc, 1982 onward)",
        "Lincoln Memorial Cent",
        "1 Cent",
        "centzinc",
        1982,
        2026,
        {
            "composition_note": "Copper-plated zinc, about 2.50 g. 1982 is the transition year and exists in both alloys.",
            "later_reverse": "The Shield reverse begins in 2010 and is not given its own date table here.",
        },
        ("LINCOLN ZINC", "SHIELD CENT"),
        ["LINCOLN CENT", "ZINC CENT"],
    )
    return rows + [copper, zinc]


ASE_YEARS = [
    # year, bullion, proof, burnished, source, provisional, note
    (1986, 5393005, 1446778, None, SOURCE, False, ""),
    (1987, 11442335, 904732, None, SOURCE, False, ""),
    (1988, 5004646, 557370, None, SOURCE, False, ""),
    (1989, 5203327, 617694, None, SOURCE, False, ""),
    (1990, 5840110, 695510, None, SOURCE, False, ""),
    (1991, 7191066, 511924, None, SOURCE, False, ""),
    (1992, 5540068, 498543, None, SOURCE, False, ""),
    (1993, 6763762, 405913, None, SOURCE, False, ""),
    (1994, 4227319, 372168, None, SOURCE, False, ""),
    (1995, 4672051, 407822, None, SOURCE, False, "Bullion proof total excludes the 1995-W anniversary proof."),
    (1996, 3603386, 498293, None, SOURCE, False, "Lowest regular-issue bullion mintage."),
    (1997, 4295004, 440315, None, SOURCE, False, ""),
    (1998, 4847549, 450728, None, SOURCE, False, ""),
    (1999, 7408640, 549330, None, SOURCE, False, ""),
    (2000, 9239132, 600743, None, SOURCE, False, ""),
    (2001, 9001711, 746398, None, SOURCE, False, ""),
    (2002, 10539026, 647342, None, SOURCE, False, ""),
    (2003, 8495008, 747831, None, SOURCE, False, ""),
    (2004, 8882754, 801602, None, SOURCE, False, ""),
    (2005, 8891025, 816663, None, SOURCE, False, ""),
    (2006, 10676522, 1092477, 466573, SOURCE, False, ""),
    (2007, 9028036, 821759, 621333, SOURCE, False, ""),
    (2008, 20583000, 700979, 533757, SOURCE, False, ""),
    (2009, 30459000, 0, 0, SOURCE, False, "No proof and no burnished Silver Eagles were struck in 2009."),
    (2010, 34764500, 849861, 0, SOURCE, False, ""),
    (2011, 40020000, 847473, 409766, SOURCE, False, "An additional 2011-S burnished issue is about 99,882."),
    (2012, 33742500, 832779, 226120, SOURCE, False, ""),
    (2013, 42675000, 934331, 221981, SOURCE, False, ""),
    (2014, 44006000, 894614, 253169, SOURCE, False, ""),
    (2015, 47000000, 696001, 200016, SOURCE, False, ""),
    (2016, 37701500, 595664, 216422, SOURCE, False, ""),
    (2017, 18065500, 513900, 176739, SOURCE, False, "Proofs were struck at West Point and San Francisco (about 389,994 W and 123,906 S)."),
    (2018, 15700000, 510902, 138947, SOURCE, False, "Proof split about 352,141 W and 158,761 S."),
    (2019, 14863500, 465821, 138140, SOURCE, False, "Proof split about 319,086 W and 146,735 S."),
    (2020, 30089500, 578777, 154261, SOURCE, False, "Includes the emergency Philadelphia no-mint-mark bullion run of about 240,000, identified by monster-box numbers."),
    (2022, 15963500, 700007, 160025, SOURCE, False, "Type 2 reverse. Proof split about 499,070 W and 200,937 S."),
    (2023, 24750000, 614022, 137018, SOURCE, False, "Type 2 reverse."),
    (2024, 24862000, None, 85905, CURATED, False, "Later 2026 sales compilations cite 24,862,000 bullion coins. An earlier snapshot cited 14,250,000."),
    (2025, 11568000, None, 71011, CURATED, True, "Bullion sales figure published in 2026 compilations (about 11,568,000) and still worth checking against the final Mint audit."),
]


def ase_year_rows() -> list[dict]:
    rows = []
    for year, bullion, proof, burnished, source, provisional, note in ASE_YEARS:
        design = "Type 2" if year >= 2022 else "Type 1"
        issue = {
            "year": year,
            "mint": "",
            "kind": "",
            "mintage": bullion,
            "tier": "SEMI" if year == 1996 else None,
            "proof": proof,
            "flags": set(),
        }
        row = coin(
            prefix="us_ase",
            series="American Silver Eagle",
            denomination="$1",
            preset="ase",
            issue=issue,
            source=source,
            item_kind="BULLION",
            keyword_labels=("SILVER EAGLE", "ASE"),
            secondary=["AMERICAN SILVER EAGLE", "1 OZ FINE SILVER"],
            mint_name="U.S. Mint",
            valid_marks=["", "W", "S", "P"],
        )
        row["extra_specs"]["design_type"] = design
        row["extra_specs"]["reverse"] = (
            "Emily Damstra eagle landing" if design == "Type 2" else "John Mercanti heraldic eagle"
        )
        row["extra_specs"]["bullion_mintage"] = bullion
        if burnished is not None:
            row["extra_specs"]["burnished_mintage"] = burnished
        if note:
            row["extra_specs"]["mintage_note"] = note
        if provisional:
            row["extra_specs"]["provisional"] = True
        if year == 2024:
            row["extra_specs"]["alternate_published_mintage"] = 14250000
        if year == 1996:
            row["extra_specs"]["key_reason"] = "Lowest mintage regular bullion Silver Eagle."
        rows.append(row)
    type1 = {
        "year": 2021,
        "mint": "",
        "kind": "",
        "mintage": 13306500,
        "tier": None,
        "proof": 299509,
        "flags": set(),
    }
    type2 = {
        "year": 2021,
        "mint": "",
        "kind": "",
        "mintage": 14968500,
        "tier": None,
        "proof": None,
        "flags": set(),
    }
    for issue, slug, label, breakdown in (
        (
            type1,
            "type1",
            "Type 1",
            {"P": 495500, "S": 1000000, "W": 11811000},
        ),
        (
            type2,
            "type2",
            "Type 2",
            {"S": 1000000, "W": 13968500},
        ),
    ):
        row = coin(
            prefix="us_ase",
            series="American Silver Eagle",
            denomination="$1",
            preset="ase",
            issue=issue,
            item_kind="BULLION",
            keyword_labels=(f"{label} SILVER EAGLE", "ASE"),
            secondary=["AMERICAN SILVER EAGLE", label.upper()],
            mint_name="U.S. Mint",
            valid_marks=["", "W", "S", "P"],
        )
        row["ref_key"] = f"us_ase_2021_{slug}"
        row["title"] = f"2021 {label} American Silver Eagle 1 oz"
        row["extra_specs"]["design_type"] = label
        row["extra_specs"]["mint_breakdown"] = breakdown
        row["extra_specs"]["combined_2021_bullion"] = 28275000
        row["extra_specs"]["mintage_note"] = (
            "Mint-level 2021 split that totals the widely published 28,275,000 bullion coins. "
            "Other compilations assign more of that total to Type 1. Both types share the 1 oz spec."
        )
        row["extra_specs"]["reverse"] = (
            "John Mercanti heraldic eagle" if slug == "type1" else "Emily Damstra eagle landing"
        )
        rows.append(row)
    proof = coin(
        prefix="us_ase",
        series="American Silver Eagle",
        denomination="$1",
        preset="ase",
        issue={
            "year": 1995,
            "mint": "W",
            "kind": "",
            "mintage": 30125,
            "tier": "KEY",
            "proof": 30125,
            "flags": {"CF"},
        },
        item_kind="BULLION",
        keyword_labels=("1995-W SILVER EAGLE", "ASE PROOF"),
        secondary=["KEY DATE SILVER EAGLE", "10TH ANNIVERSARY"],
        mint_name="U.S. Mint (West Point)",
    )
    proof["title"] = "1995-W American Silver Eagle Proof"
    proof["extra_specs"]["finish"] = "Proof"
    proof["extra_specs"]["key_reason"] = "Sold only in the 1995 10th Anniversary Gold Eagle set. Lowest mintage Silver Eagle."
    rows.append(proof)
    rows.sort(key=lambda r: (r["year_start"], r["ref_key"]))
    return rows


def variety(
    ref,
    title,
    series,
    denomination,
    preset,
    year,
    mint,
    parent,
    catalog,
    diagnostics,
    extra,
    source=CURATED,
    mintage=None,
    key=True,
    counterfeit=True,
):
    issue = {
        "year": year,
        "mint": mint,
        "kind": "",
        "mintage": mintage,
        "tier": "KEY" if key else None,
        "proof": None,
        "flags": {"CF"} if counterfeit else set(),
    }
    row = coin(
        prefix="us_variety",
        series=series,
        denomination=denomination,
        preset=preset,
        issue=issue,
        source=source,
        item_kind="VARIETY",
        keyword_labels=(title, series),
        secondary=["VARIETY", "ERROR"],
        catalog=catalog,
    )
    row["ref_key"] = ref
    row["title"] = title
    row["extra_specs"] = {
        "parent_ref_key": parent,
        "diagnostics": diagnostics,
        **extra,
    }
    if key and "key_tier" not in row["extra_specs"]:
        row["extra_specs"]["key_tier"] = "KEY_DATE"
    row["is_key_date"] = key
    row["is_high_counterfeit_risk"] = counterfeit
    return row


def varieties() -> list[dict]:
    return [
        variety(
            "us_variety_lincoln_1955_ddo",
            "1955 Doubled Die Obverse Lincoln Cent",
            "Lincoln Wheat Cent",
            "1 Cent",
            "cent",
            1955,
            "",
            "us_lincoln_1955",
            {"FS": "FS-101", "CONECA": "DDO-001", "PCGS": "2825"},
            [
                "Strong spread on LIBERTY, IN GOD WE TRUST, and the date, all in the same direction.",
                "Not machine doubling: the secondary letters are raised and rounded, not a flat shelf.",
            ],
            {
                "error_type": "doubled_die_obverse",
                "mintage_is_estimate": True,
                "mintage_note": "About 20,000 to 24,000 pieces are the usual estimate. They are included in the 1955 Philadelphia business-strike total.",
            },
            mintage=24000,
        ),
        variety(
            "us_variety_lincoln_1972_ddo",
            "1972 Doubled Die Obverse Lincoln Cent",
            "Lincoln Memorial Cent",
            "1 Cent",
            "cent",
            1972,
            "",
            "us_lincoln_1972",
            {"FS": "FS-101", "CONECA": "1-O-I"},
            [
                "The strong FS-101 doubling shows a wide spread on LIBERTY and IN GOD WE TRUST.",
                "Lesser 1972 doubled dies (FS-102, FS-103, and others) exist and are much less dramatic.",
            ],
            {"error_type": "doubled_die_obverse", "mintage_is_estimate": True},
            mintage=250000,
        ),
        variety(
            "us_variety_lincoln_1960_small_date",
            "1960 Small Date Lincoln Memorial Cent",
            "Lincoln Memorial Cent",
            "1 Cent",
            "cent",
            1960,
            "",
            "us_lincoln_1960",
            {"variety": "Small Date"},
            [
                "Small Date has a delicate date. The 6 has a shorter tail than the Large Date.",
                "The Mint did not publish a small-date versus large-date split.",
            ],
            {
                "error_type": "date_size",
                "mintage_note": "No official mintage. The small date is the scarcer 1960 Philadelphia variety.",
            },
            mintage=None,
        ),
        variety(
            "us_variety_lincoln_1960_d_small_date",
            "1960-D Small Date Lincoln Memorial Cent",
            "Lincoln Memorial Cent",
            "1 Cent",
            "cent",
            1960,
            "D",
            "us_lincoln_1960_d",
            {"variety": "Small Date"},
            [
                "Same small-date diagnostics as the Philadelphia coin, with a D mint mark.",
                "More available than the 1960 Philadelphia small date.",
            ],
            {"error_type": "date_size", "key_tier": "SEMI_KEY"},
            mintage=None,
        ),
        variety(
            "us_variety_lincoln_1970_s_small_date",
            "1970-S Small Date Lincoln Memorial Cent",
            "Lincoln Memorial Cent",
            "1 Cent",
            "cent",
            1970,
            "S",
            "us_lincoln_1970_s",
            {"variety": "Small Date"},
            [
                "Small Date sits level, and the top of the 7 lines up with the 9 and 0.",
                "Large Date sits lower, and the 7 has a longer crossbar.",
                "This is the business-strike small date, the scarce 1970-S variety.",
            ],
            {
                "error_type": "date_size",
                "mintage_note": "The Mint did not publish a small-date split of the 1970-S cent.",
            },
            mintage=None,
        ),
        variety(
            "us_variety_buffalo_1937_d_three_leg",
            "1937-D Three-Legged Buffalo Nickel",
            "Buffalo Nickel",
            "5 Cents",
            "nickel",
            1937,
            "D",
            "us_buffalo_1937_d",
            {"FS": "FS-901", "PCGS": "3982"},
            [
                "The foreleg is missing because the die was over-polished. The hind leg is weak but present.",
                "Must be a genuine 1937-D. A removed leg on a normal coin leaves a scar or a tooled field.",
            ],
            {
                "error_type": "die_abrasion",
                "mintage_is_estimate": True,
                "mintage_note": "No official split. Often estimated around 20,000. Included in the 17,826,000 1937-D total.",
            },
            mintage=20000,
        ),
        variety(
            "us_variety_morgan_1878_8tf",
            "1878 8 Tailfeathers Morgan Dollar",
            "Morgan Dollar",
            "$1",
            "dollar90",
            1878,
            "",
            "us_morgan_1878",
            {"VAM": "8TF", "PCGS": "7072"},
            [
                "The eagle has eight tail feathers. Later 1878 dies show seven, or a 7/8 tailfeather overlay.",
                "Representative 8TF VAMs include the VAM-9 and VAM-14 family. This row is the major reverse type, not one VAM.",
            ],
            {
                "error_type": "major_design_variety",
                "vam": "8TF family (VAM-9, VAM-14, and others)",
                "mintage_is_estimate": True,
                "mintage_note": "Traditional catalog split of about 750,000. The parent row holds the combined 10,508,800 Philadelphia total.",
            },
            mintage=750000,
            counterfeit=False,
        ),
        variety(
            "us_variety_lincoln_1922_plain",
            "1922 No D Lincoln Cent (Plain)",
            "Lincoln Wheat Cent",
            "1 Cent",
            "cent",
            1922,
            "",
            "us_lincoln_1922_d",
            {"FS": "FS-401", "PCGS": "3285", "die_pair": "2"},
            [
                "Strong reverse (Die Pair 2) shows sharp wheat lines and no D. That is the scarce plain cent.",
                "Weak-reverse pairs are often a worn or grease-filled D and are worth much less.",
                "There is no 1922 Philadelphia cent. A missing mint mark is a Denver die variety, not a removed mark.",
            ],
            {
                "error_type": "missing_mintmark",
                "mintage_note": "No separate Mint figure. The host 1922-D mintage is 7,160,000.",
            },
            mintage=None,
        ),
        variety(
            "us_variety_lincoln_1943_copper",
            "1943 Copper Lincoln Cent",
            "Lincoln Wheat Cent",
            "1 Cent",
            "cent",
            1943,
            "",
            "us_lincoln_1943",
            {"error": "off-metal bronze"},
            [
                "Non-magnetic. Weight near 3.11 g, not the 2.70 g steel cent.",
                "The date style must match 1943. Altered 1948 cents are the usual fake.",
            ],
            {
                "error_type": "off_metal",
                "mintage_meaning": "approximate known genuine population, not a Mint production figure",
                "mintage_is_estimate": True,
            },
            mintage=20,
        ),
        variety(
            "us_variety_lincoln_1943_d_copper",
            "1943-D Copper Lincoln Cent",
            "Lincoln Wheat Cent",
            "1 Cent",
            "cent",
            1943,
            "D",
            "us_lincoln_1943_d",
            {"error": "off-metal bronze"},
            [
                "Non-magnetic Denver off-metal cent. A genuine D mint mark must remain.",
                "Weight near 3.11 g. Extremely few genuine examples are known.",
            ],
            {
                "error_type": "off_metal",
                "mintage_meaning": "approximate known genuine population",
                "mintage_is_estimate": True,
            },
            mintage=1,
        ),
        variety(
            "us_variety_lincoln_1943_s_copper",
            "1943-S Copper Lincoln Cent",
            "Lincoln Wheat Cent",
            "1 Cent",
            "cent",
            1943,
            "S",
            "us_lincoln_1943_s",
            {"error": "off-metal bronze"},
            [
                "Non-magnetic San Francisco off-metal cent with a genuine S mint mark.",
                "Weight near 3.11 g. A handful of genuine pieces are known.",
            ],
            {
                "error_type": "off_metal",
                "mintage_meaning": "approximate known genuine population",
                "mintage_is_estimate": True,
            },
            mintage=5,
        ),
        variety(
            "us_variety_mercury_1942_1",
            "1942/1 Mercury Dime Overdate",
            "Mercury Dime",
            "10 Cents",
            "dime90",
            1942,
            "",
            "us_mercury_1942",
            {"overdate": "1942/1"},
            [
                "A 1 shows under the 2 of the date. The underlying digit is visible at the front of the 2.",
                "Philadelphia issue, no mint mark. The Denver overdate is a different row.",
            ],
            {"error_type": "overdate", "fs_note": "Cataloged as the 1942/1 overdate."},
            mintage=None,
        ),
        variety(
            "us_variety_mercury_1942_1_d",
            "1942/1-D Mercury Dime Overdate",
            "Mercury Dime",
            "10 Cents",
            "dime90",
            1942,
            "D",
            "us_mercury_1942_d",
            {"overdate": "1942/1-D"},
            [
                "Same 1942/1 overdate with a D mint mark on the reverse.",
                "Check that the D is genuine and that the 1 is under the 2, not damage.",
            ],
            {"error_type": "overdate"},
            mintage=None,
        ),
        variety(
            "us_variety_buffalo_1938_d_over_s",
            "1938-D/S Buffalo Nickel",
            "Buffalo Nickel",
            "5 Cents",
            "nickel",
            1938,
            "D",
            "us_buffalo_1938_d",
            {"overmintmark": "D/S"},
            [
                "An S shows under the D mint mark.",
                "1938 Buffalo nickels were struck only at Denver, so a plain S Buffalo nickel is not a normal issue.",
            ],
            {"error_type": "overmintmark"},
            mintage=None,
            counterfeit=False,
        ),
        variety(
            "us_variety_buffalo_1918_7_d",
            "1918/7-D Buffalo Nickel Overdate",
            "Buffalo Nickel",
            "5 Cents",
            "nickel",
            1918,
            "D",
            "us_buffalo_1918_d",
            {"overdate": "1918/7-D"},
            [
                "A 7 shows under the 8 of the date, with the D mint mark.",
                "The overdate is included in the 8,362,000 1918-D mintage.",
            ],
            {"error_type": "overdate"},
            mintage=None,
        ),
        variety(
            "us_variety_slq_1918_7_s",
            "1918/7-S Standing Liberty Quarter Overdate",
            "Standing Liberty Quarter",
            "25 Cents",
            "quarter90",
            1918,
            "S",
            "us_slq_1918_s",
            {"overdate": "1918/7-S"},
            [
                "A 7 shows under the final 8 of the date. The S mint mark is on the obverse.",
                "Included in the 11,072,000 1918-S mintage. Full Head examples are a strike designation on top of the overdate.",
            ],
            {"error_type": "overdate"},
            mintage=None,
        ),
    ]


def gold_22k(fine: str, gross: str, diameter: str) -> dict:
    return dict(
        metal_type="GOLD",
        purity="0.916700",
        weight_value=fine,
        weight_unit="OZ_T",
        fine_troy_oz=fine,
        gross_weight_grams=gross,
        diameter_mm=diameter,
        thickness_mm=None,
        edge_type="Reeded",
        composition="91.67% Gold, 8.33% Copper (22 karat, 1 troy oz fine on the 1 oz coin)",
    )


def gold_9999(fine: str, gross: str, diameter: str, thickness: str | None = None) -> dict:
    return dict(
        metal_type="GOLD",
        purity="0.999900",
        weight_value=fine,
        weight_unit="OZ_T",
        fine_troy_oz=fine,
        gross_weight_grams=gross,
        diameter_mm=diameter,
        thickness_mm=thickness,
        edge_type="Reeded",
        composition="99.99% Gold",
    )


def silver_999(fine: str, gross: str, diameter: str, thickness: str | None, purity="0.999000", composition="99.9% Silver") -> dict:
    return dict(
        metal_type="SILVER",
        purity=purity,
        weight_value=fine,
        weight_unit="OZ_T",
        fine_troy_oz=fine,
        gross_weight_grams=gross,
        diameter_mm=diameter,
        thickness_mm=thickness,
        edge_type="Reeded",
        composition=composition,
    )


def product_row(ref, title, country, series, denomination, year_start, year_end, mint, marks, physical, keywords, secondary, extra, source, kind="BULLION", key=False, counterfeit=True, catalog=None):
    row = {
        "ref_key": ref,
        "item_kind": kind,
        "title": title,
        "country": country,
        "series": series,
        "denomination": denomination,
        "year_start": year_start,
        "year_end": year_end,
        "mint_or_refiner": mint,
        "valid_mint_marks": marks,
        "mintage": None,
        "is_key_date": key,
        "is_high_counterfeit_risk": counterfeit,
        "catalog_numbers": catalog or {},
        "keywords": keywords,
        "secondary_keywords": secondary,
        "extra_specs": extra,
        "sync_tier": "STATIC",
        "source_name": source,
    }
    row.update(physical)
    return row


def bullion_rows(root_numismatics: list[dict]) -> list[dict]:
    keep = {"us_ase_1oz", "ca_silver_maple_1oz", "vintage_engelhard_10oz_p_series"}
    rows = [dict(item) for item in root_numismatics if item["ref_key"] in keep]
    rows.append(
        product_row(
            "us_ase_type2_1oz",
            "American Silver Eagle Type 2 1 oz",
            "United States",
            "American Silver Eagle",
            "$1",
            2021,
            2030,
            "U.S. Mint",
            ["", "W", "S"],
            PRESETS["ase"],
            ["AMERICAN SILVER EAGLE TYPE 2", "ASE TYPE 2", "1 OZ FINE SILVER"],
            ["DAMSTRA REVERSE", "WALKING LIBERTY"],
            {
                "design_type": "Type 2",
                "reverse_designer": "Emily Damstra",
                "security_note": "Type 2 is the 2021 reverse change. Later years add further anti-counterfeit devices; confirm the dated coin.",
                "parent_type_ref_key": "us_ase_1oz",
            },
            SOURCE,
        )
    )
    age_fracs = [
        ("us_age_1oz", "American Gold Eagle 1 oz", "50 Dollars", "1.000000", "33.9310", "32.70", 1986),
        ("us_age_1_2oz", "American Gold Eagle 1/2 oz", "25 Dollars", "0.500000", "16.9650", "27.00", 1986),
        ("us_age_1_4oz", "American Gold Eagle 1/4 oz", "10 Dollars", "0.250000", "8.4830", "22.00", 1986),
        ("us_age_1_10oz", "American Gold Eagle 1/10 oz", "5 Dollars", "0.100000", "3.3930", "16.50", 1986),
    ]
    for ref, title, denom, fine, gross, dia, year in age_fracs:
        phys = gold_22k(fine, gross, dia)
        phys["composition"] = "91.67% Gold, 3% Silver, 5.33% Copper"
        rows.append(
            product_row(
                ref,
                title,
                "United States",
                "American Gold Eagle",
                denom,
                year,
                2030,
                "U.S. Mint",
                ["", "W"],
                phys,
                [title.upper(), "AMERICAN GOLD EAGLE", f"{fine} OZ FINE GOLD"],
                ["GOLD EAGLE", "22K"],
                {"family": "Saint-Gaudens obverse, family of eagles reverse", "fine_troy_oz_stated": fine},
                SOURCE,
            )
        )
    rows.append(
        product_row(
            "us_gold_buffalo_1oz",
            "American Gold Buffalo 1 oz",
            "United States",
            "American Buffalo",
            "50 Dollars",
            2006,
            2030,
            "U.S. Mint",
            ["W", ""],
            gold_9999("1.000000", "31.1035", "32.70", "2.95"),
            ["AMERICAN GOLD BUFFALO", "24K BUFFALO", "1 OZ 9999 GOLD"],
            ["GOLD BUFFALO", "INDIAN HEAD"],
            {"design": "James Earle Fraser buffalo nickel devices, 24 karat"},
            SOURCE,
        )
    )
    maple_gold = [
        ("ca_gold_maple_1oz", "Canadian Gold Maple Leaf 1 oz", "50 Dollars", "1.000000", "31.1035", "30.00"),
        ("ca_gold_maple_1_2oz", "Canadian Gold Maple Leaf 1/2 oz", "20 Dollars", "0.500000", "15.5518", "25.00"),
        ("ca_gold_maple_1_4oz", "Canadian Gold Maple Leaf 1/4 oz", "10 Dollars", "0.250000", "7.7759", "20.00"),
        ("ca_gold_maple_1_10oz", "Canadian Gold Maple Leaf 1/10 oz", "5 Dollars", "0.100000", "3.1103", "16.00"),
        ("ca_gold_maple_1_20oz", "Canadian Gold Maple Leaf 1/20 oz", "1 Dollar", "0.050000", "1.5552", "14.00"),
    ]
    for ref, title, denom, fine, gross, dia in maple_gold:
        rows.append(
            product_row(
                ref,
                title,
                "Canada",
                "Gold Maple Leaf",
                denom,
                1979,
                2030,
                "Royal Canadian Mint",
                [""],
                gold_9999(fine, gross, dia),
                [title.upper(), "MAPLE LEAF", "9999 GOLD"],
                ["RCM", "FINE GOLD"],
                {
                    "security_features": ["radial lines", "micro-engraved maple leaf on later issues", "Bullion DNA on recent coins"],
                    "fineness_note": "The 1 oz gold Maple moved from .999 to .9999. This row uses the .9999 spec.",
                },
                CURATED,
            )
        )
    rows.append(
        product_row(
            "gb_silver_britannia_1oz",
            "British Silver Britannia 1 oz",
            "United Kingdom",
            "Silver Britannia",
            "2 Pounds",
            1997,
            2030,
            "The Royal Mint",
            [""],
            silver_999("1.000000", "31.2100", "38.61", "3.00", "0.999000", "99.9% Silver (later issues 99.99%)"),
            ["SILVER BRITANNIA", "BRITANNIA 1 OZ", "1 OZ FINE SILVER"],
            ["ELIZABETH II", "CHARLES III"],
            {
                "security_features": ["latent image", "microtext", "surface animation on recent issues"],
                "fineness_note": "Early silver Britannias are .958 or .999. Recent 1 oz coins are .999 or .9999. Confirm the dated inscription.",
            },
            CURATED,
        )
    )
    brit_gold = [
        ("gb_gold_britannia_1oz", "British Gold Britannia 1 oz", "100 Pounds", "1.000000", "31.1040", "32.69"),
        ("gb_gold_britannia_1_2oz", "British Gold Britannia 1/2 oz", "50 Pounds", "0.500000", "15.5520", "27.00"),
        ("gb_gold_britannia_1_4oz", "British Gold Britannia 1/4 oz", "25 Pounds", "0.250000", "7.7760", "22.00"),
        ("gb_gold_britannia_1_10oz", "British Gold Britannia 1/10 oz", "10 Pounds", "0.100000", "3.1100", "16.50"),
    ]
    for ref, title, denom, fine, gross, dia in brit_gold:
        rows.append(
            product_row(
                ref,
                title,
                "United Kingdom",
                "Gold Britannia",
                denom,
                1987,
                2030,
                "The Royal Mint",
                [""],
                gold_9999(fine, gross, dia),
                [title.upper(), "GOLD BRITANNIA", "9999"],
                ["BRITANNIA", "ROYAL MINT"],
                {
                    "fineness_note": "1987-2012 gold Britannias are 22 karat. From 2013 the gold Britannia is .9999. This row uses the current .9999 spec.",
                    "security_features": ["latent image", "microtext", "surface animation on recent issues"],
                },
                CURATED,
            )
        )
    krug = [
        ("za_krugerrand_1oz", "South African Krugerrand 1 oz", "1.000000", "33.9300", "32.70", "KRUGERRAND", "1 OZ FINE GOLD"),
        ("za_krugerrand_1_2oz", "South African Krugerrand 1/2 oz", "0.500000", "16.9650", "27.00", "HALF KRUGERRAND", "1/2 OZ FINE GOLD"),
        ("za_krugerrand_1_4oz", "South African Krugerrand 1/4 oz", "0.250000", "8.4820", "22.00", "QUARTER KRUGERRAND", "1/4 OZ FINE GOLD"),
        ("za_krugerrand_1_10oz", "South African Krugerrand 1/10 oz", "0.100000", "3.3930", "16.50", "1/10 KRUGERRAND", "1/10 OZ FINE GOLD"),
    ]
    for ref, title, fine, gross, dia, kw, sec in krug:
        phys = gold_22k(fine, gross, dia)
        phys["composition"] = "91.67% Gold, 8.33% Copper"
        rows.append(
            product_row(
                ref,
                title,
                "South Africa",
                "Krugerrand",
                "",
                1967 if "1oz" in ref and "1_" not in ref else 1980,
                2030,
                "South African Mint / Rand Refinery",
                [""],
                phys,
                [kw, "KRUGERRAND", "FYNGOUD", "SPRINGBOK"],
                [sec, "22K"],
                {"obverse": "Paul Kruger", "reverse": "Springbok", "face_value": "None on the classic issues"},
                CURATED,
            )
        )
    libertad = [
        ("mx_libertad_silver_1oz", "Mexican Libertad 1 oz Silver", "SILVER", "1.000000", "31.1030", "40.00", "0.999000", "99.9% Silver", 1982),
        ("mx_libertad_silver_1_2oz", "Mexican Libertad 1/2 oz Silver", "SILVER", "0.500000", "15.5515", "33.00", "0.999000", "99.9% Silver", 1991),
        ("mx_libertad_silver_1_4oz", "Mexican Libertad 1/4 oz Silver", "SILVER", "0.250000", "7.7758", "27.00", "0.999000", "99.9% Silver", 1991),
        ("mx_libertad_silver_1_10oz", "Mexican Libertad 1/10 oz Silver", "SILVER", "0.100000", "3.1103", "20.00", "0.999000", "99.9% Silver", 1991),
        ("mx_libertad_silver_1_20oz", "Mexican Libertad 1/20 oz Silver", "SILVER", "0.050000", "1.5552", "16.00", "0.999000", "99.9% Silver", 1991),
        ("mx_libertad_gold_1oz", "Mexican Libertad 1 oz Gold", "GOLD", "1.000000", "31.1035", "34.50", "0.999000", "99.9% Gold", 1981),
        ("mx_libertad_gold_1_2oz", "Mexican Libertad 1/2 oz Gold", "GOLD", "0.500000", "15.5518", "29.00", "0.999000", "99.9% Gold", 1991),
        ("mx_libertad_gold_1_4oz", "Mexican Libertad 1/4 oz Gold", "GOLD", "0.250000", "7.7759", "23.00", "0.999000", "99.9% Gold", 1991),
        ("mx_libertad_gold_1_10oz", "Mexican Libertad 1/10 oz Gold", "GOLD", "0.100000", "3.1103", "16.00", "0.999000", "99.9% Gold", 1991),
    ]
    for ref, title, metal, fine, gross, dia, purity, comp, year in libertad:
        if metal == "SILVER":
            phys = silver_999(fine, gross, dia, None, purity, comp)
        else:
            phys = gold_9999(fine, gross, dia)
            phys["purity"] = purity
            phys["composition"] = comp
        rows.append(
            product_row(
                ref,
                title,
                "Mexico",
                "Libertad",
                "1 Onza" if fine == "1.000000" else "",
                year,
                2030,
                "Casa de Moneda de México",
                ["Mo", ""],
                phys,
                [title.upper(), "LIBERTAD", "ONZA"],
                ["WINGED VICTORY", metal],
                {"reverse": "Winged Victory (Angel of Independence)", "mint_mark": "Mo on many issues"},
                CURATED,
            )
        )
    bars = [
        ("vintage_engelhard_1oz_p_series", "Engelhard 1 oz Silver Poured Bar (P-Series)", "P-Series Poured 1 oz", "1.000000", "31.1035", 1980, 1986, True, "P"),
        ("vintage_engelhard_5oz_p_series", "Engelhard 5 oz Silver Poured Bar (P-Series)", "P-Series Poured 5 oz", "5.000000", "155.5175", 1980, 1986, True, "P"),
        ("vintage_engelhard_100oz_p_series", "Engelhard 100 oz Silver Poured Bar (P-Series)", "P-Series Poured 100 oz", "100.000000", "3110.3500", 1970, 1986, True, "P"),
        ("vintage_engelhard_10oz_c_series", "Engelhard 10 oz Silver Poured Bar (C-Series)", "C-Series Poured 10 oz", "10.000000", "311.0350", 1984, 1988, True, "C"),
        ("vintage_engelhard_10oz_extruded", "Engelhard 10 oz Silver Extruded Bar", "Extruded 10 oz", "10.000000", "311.0350", 1986, 1999, False, ""),
        ("vintage_jm_1oz_bar", "Johnson Matthey 1 oz Silver Bar", "JM Vintage 1 oz", "1.000000", "31.1035", 1970, 1995, False, "JM"),
        ("vintage_jm_5oz_bar", "Johnson Matthey 5 oz Silver Bar", "JM Vintage 5 oz", "5.000000", "155.5175", 1970, 1995, False, "JM"),
        ("vintage_jm_10oz_bar", "Johnson Matthey 10 oz Silver Bar", "JM Vintage 10 oz", "10.000000", "311.0350", 1970, 1995, True, "JM"),
        ("vintage_jm_100oz_bar", "Johnson Matthey 100 oz Silver Bar", "JM Vintage 100 oz", "100.000000", "3110.3500", 1960, 1995, True, "JM"),
        ("vintage_jm_prospector_1oz", "Johnson Matthey Prospector 1 oz Silver Round", "JM Prospector", "1.000000", "31.1030", 1982, 1990, False, ""),
    ]
    for ref, title, series, fine, gross, y1, y2, key, prefix in bars:
        refiner = "Johnson Matthey" if ref.startswith("vintage_jm") else "Engelhard"
        kws = [title.upper(), refiner.upper(), "999 FINE SILVER", "999+"]
        if prefix == "P":
            kws += ["P SERIES", "P PREFIX", "POURED", "P LOAF"]
        elif prefix == "C":
            kws += ["C SERIES", "C PREFIX", "POURED"]
        elif prefix == "JM":
            kws += ["JOHNSON MATTHEY", "JM ASSAY", "JM BAR"]
        elif "EXTRUDED" in title.upper() or "extruded" in series.lower():
            kws += ["EXTRUDED", "PRESSED BAR"]
        if "PROSPECTOR" in title.upper():
            kws += ["PROSPECTOR", "JM ROUND"]
        rows.append(
            product_row(
                ref,
                title,
                "United States",
                series,
                "",
                y1,
                y2,
                refiner,
                [],
                dict(
                    metal_type="SILVER",
                    purity="0.999000",
                    weight_value=fine,
                    weight_unit="OZ_T",
                    fine_troy_oz=fine,
                    gross_weight_grams=gross,
                    diameter_mm=None,
                    thickness_mm=None,
                    edge_type="",
                    composition="99.9% Fine Silver",
                ),
                kws,
                ["VINTAGE BAR", "HALLMARK"],
                {
                    "refiner": refiner,
                    "serial_prefix": prefix or None,
                    "match_hints": kws[:6],
                    "security_features": [
                        "Raised refiner name and purity stamp",
                        "Weight and serial number",
                        "Prefix P is the early poured loaf; prefix C is the later poured serial series",
                    ],
                },
                CURATED,
                kind="VINTAGE_BAR",
                key=key,
                counterfeit=True,
            )
        )
    return rows


def note_row(**kwargs):
    base = {
        "country": "United States",
        "series": "",
        "denomination": "",
        "friedberg_number": "",
        "pick_number": "",
        "charter_number": None,
        "frb_district": "",
        "seal_color": "",
        "size_class": "SMALL",
        "width_mm": "156.00",
        "height_mm": "66.30",
        "signatures": [],
        "serial_range_start": None,
        "serial_range_end": None,
        "print_run_size": None,
        "is_scarce_run": False,
        "keywords": [],
        "extra_specs": {},
        "sync_tier": "STATIC",
        "source_name": CURATED,
    }
    base.update(kwargs)
    return base


def banknote_packs(root_notes: list[dict]) -> tuple[list, list, list]:
    by_key = {n["ref_key"]: n for n in root_notes}
    friedberg = [by_key["us_fr_237_1899_silver_cert"], by_key["us_fr_1600_1928_red_seal"]]
    stars = [by_key["us_star_run_2013_1_b_scarce"]]
    goldbacks = [by_key["goldback_utah_alpha_1"]]

    additions = [
        note_row(
            ref_key="us_fr_1500_1928_us_note",
            record_kind="BANKNOTE",
            title="1928 $1 United States Note (Red Seal)",
            series="1928",
            denomination="$1",
            friedberg_number="Fr. 1500",
            seal_color="Red",
            signatures=["Woods", "Woodin"],
            print_run_size=1872012,
            keywords=["1928 RED SEAL $1", "FR 1500", "FUNNYBACK", "UNITED STATES NOTE"],
            extra_specs={
                "popular_name": "Funnyback",
                "obligation": "United States Note",
                "print_note": "About 1,872,012 printed. Most were released in Puerto Rico in 1948-1949 rather than in the initial U.S. release.",
                "correction_note": "The root demo row us_fr_1600_1928_red_seal assigns Fr. 1600 to this red-seal note. Friedberg Fr. 1500 is the 1928 $1 United States Note. Fr. 1600 is the silver certificate.",
            },
        ),
        note_row(
            ref_key="us_fr_1600_1928_silver_cert",
            record_kind="BANKNOTE",
            title="1928 $1 Silver Certificate (Funnyback)",
            series="1928",
            denomination="$1",
            friedberg_number="Fr. 1600",
            seal_color="Blue",
            signatures=["Tate", "Mellon"],
            print_run_size=638296908,
            keywords=["1928 $1 SILVER CERTIFICATE", "FR 1600", "FUNNYBACK", "TATE MELLON"],
            extra_specs={
                "popular_name": "Funnyback",
                "obligation": "Silver Certificate",
                "correction_note": "Authoritative Fr. 1600 row. Do not use the root demo key us_fr_1600_1928_red_seal for this Friedberg number.",
            },
        ),
        note_row(
            ref_key="us_fr_1601_1928a_silver_cert",
            record_kind="BANKNOTE",
            title="1928A $1 Silver Certificate",
            series="1928A",
            denomination="$1",
            friedberg_number="Fr. 1601",
            seal_color="Blue",
            signatures=["Woods", "Mellon"],
            print_run_size=226780950,
            keywords=["1928A $1", "FR 1601", "SILVER CERTIFICATE"],
            extra_specs={"obligation": "Silver Certificate", "popular_name": "Funnyback"},
        ),
        note_row(
            ref_key="us_fr_1602_1928b_silver_cert",
            record_kind="BANKNOTE",
            title="1928B $1 Silver Certificate",
            series="1928B",
            denomination="$1",
            friedberg_number="Fr. 1602",
            seal_color="Blue",
            signatures=["Woods", "Mills"],
            keywords=["1928B $1", "FR 1602", "SILVER CERTIFICATE"],
            extra_specs={"obligation": "Silver Certificate"},
        ),
        note_row(
            ref_key="us_fr_1603_1928c_silver_cert",
            record_kind="BANKNOTE",
            title="1928C $1 Silver Certificate",
            series="1928C",
            denomination="$1",
            friedberg_number="Fr. 1603",
            seal_color="Blue",
            signatures=["Woods", "Woodin"],
            print_run_size=5364348,
            is_scarce_run=True,
            keywords=["1928C $1", "FR 1603", "SCARCE SILVER CERTIFICATE"],
            extra_specs={"scarce": True, "obligation": "Silver Certificate"},
        ),
        note_row(
            ref_key="us_fr_1604_1928d_silver_cert",
            record_kind="BANKNOTE",
            title="1928D $1 Silver Certificate",
            series="1928D",
            denomination="$1",
            friedberg_number="Fr. 1604",
            seal_color="Blue",
            signatures=["Julian", "Woodin"],
            keywords=["1928D $1", "FR 1604"],
            extra_specs={"scarce": True, "obligation": "Silver Certificate"},
        ),
        note_row(
            ref_key="us_fr_1605_1928e_silver_cert",
            record_kind="BANKNOTE",
            title="1928E $1 Silver Certificate",
            series="1928E",
            denomination="$1",
            friedberg_number="Fr. 1605",
            seal_color="Blue",
            signatures=["Julian", "Morgenthau"],
            is_scarce_run=True,
            keywords=["1928E $1", "FR 1605", "KEY SILVER CERTIFICATE"],
            extra_specs={"scarce": True, "key_small_size_note": True, "obligation": "Silver Certificate"},
        ),
        note_row(
            ref_key="us_fr_1606_1934_silver_cert",
            record_kind="BANKNOTE",
            title="1934 $1 Silver Certificate",
            series="1934",
            denomination="$1",
            friedberg_number="Fr. 1606",
            seal_color="Blue",
            signatures=["Julian", "Morgenthau"],
            keywords=["1934 $1 SILVER CERTIFICATE", "FR 1606"],
            extra_specs={"obligation": "Silver Certificate"},
        ),
        note_row(
            ref_key="us_fr_1607_1935_silver_cert",
            record_kind="BANKNOTE",
            title="1935 $1 Silver Certificate",
            series="1935",
            denomination="$1",
            friedberg_number="Fr. 1607",
            seal_color="Blue",
            signatures=["Julian", "Morgenthau"],
            keywords=["1935 $1", "FR 1607", "SILVER CERTIFICATE"],
            extra_specs={"obligation": "Silver Certificate"},
        ),
        note_row(
            ref_key="us_fr_1608_1935a_silver_cert",
            record_kind="BANKNOTE",
            title="1935A $1 Silver Certificate",
            series="1935A",
            denomination="$1",
            friedberg_number="Fr. 1608",
            seal_color="Blue",
            signatures=["Julian", "Morgenthau"],
            keywords=["1935A $1", "FR 1608", "SILVER CERTIFICATE"],
            extra_specs={"obligation": "Silver Certificate", "related": ["Fr. 2300 Hawaii", "Fr. 2306 North Africa"]},
        ),
        note_row(
            ref_key="us_fr_1619_1957_silver_cert",
            record_kind="BANKNOTE",
            title="1957 $1 Silver Certificate",
            series="1957",
            denomination="$1",
            friedberg_number="Fr. 1619",
            seal_color="Blue",
            signatures=["Priest", "Anderson"],
            keywords=["1957 $1", "FR 1619", "SILVER CERTIFICATE"],
            extra_specs={"obligation": "Silver Certificate", "index_note": "Late small-size $1 silver certificate. Confirm the series letter before using a narrower Friedberg suffix."},
        ),
        note_row(
            ref_key="us_fr_2300_1935a_hawaii",
            record_kind="BANKNOTE",
            title="1935A $1 Hawaii Silver Certificate",
            series="1935A",
            denomination="$1",
            friedberg_number="Fr. 2300",
            seal_color="Brown",
            signatures=["Julian", "Morgenthau"],
            keywords=["HAWAII $1", "FR 2300", "1935A HAWAII", "BROWN SEAL"],
            extra_specs={"overprint": "HAWAII", "wwii_emergency": True, "popular_name": "Hawaii overprint"},
        ),
        note_row(
            ref_key="us_fr_2306_1935a_north_africa",
            record_kind="BANKNOTE",
            title="1935A $1 North Africa Silver Certificate",
            series="1935A",
            denomination="$1",
            friedberg_number="Fr. 2306",
            seal_color="Yellow",
            signatures=["Julian", "Morgenthau"],
            keywords=["NORTH AFRICA $1", "FR 2306", "YELLOW SEAL"],
            extra_specs={"overprint": "None on the face beyond the yellow seal", "wwii_emergency": True, "popular_name": "North Africa yellow seal"},
        ),
        note_row(
            ref_key="us_fr_40_1923_legal_tender",
            record_kind="BANKNOTE",
            title="1923 $1 Legal Tender Note",
            series="1923",
            denomination="$1",
            friedberg_number="Fr. 40",
            seal_color="Red",
            size_class="LARGE",
            width_mm="187.00",
            height_mm="79.00",
            signatures=["Speelman", "White"],
            keywords=["1923 $1 RED SEAL", "FR 40", "LARGE SIZE $1"],
            extra_specs={"obligation": "United States Note", "size": "Large"},
        ),
        note_row(
            ref_key="us_fr_122_1901_bison",
            record_kind="BANKNOTE",
            title="1901 $10 Legal Tender Note (Bison)",
            series="1901",
            denomination="$10",
            friedberg_number="Fr. 122",
            seal_color="Red",
            size_class="LARGE",
            width_mm="187.00",
            height_mm="79.00",
            signatures=["Speelman", "White"],
            keywords=["1901 $10 BISON", "FR 122", "BISON NOTE"],
            extra_specs={"popular_name": "Bison", "signature_note": "Fr. 122 is the common Speelman-White signature combination of the 1901 $10."},
        ),
        note_row(
            ref_key="us_fr_281_1899_chief",
            record_kind="BANKNOTE",
            title="1899 $5 Silver Certificate (Chief)",
            series="1899",
            denomination="$5",
            friedberg_number="Fr. 281",
            seal_color="Blue",
            size_class="LARGE",
            width_mm="187.00",
            height_mm="79.00",
            signatures=["Speelman", "White"],
            keywords=["1899 $5 CHIEF", "FR 281", "CHIEF ONEPAPA"],
            extra_specs={"popular_name": "Chief", "portrait": "Chief Running Antelope", "signature_note": "Fr. 281 is the common Speelman-White $5 Chief."},
        ),
        note_row(
            ref_key="us_fr_224_1896_educational",
            record_kind="BANKNOTE",
            title="1896 $1 Silver Certificate (Educational)",
            series="1896",
            denomination="$1",
            friedberg_number="Fr. 224",
            seal_color="Blue",
            size_class="LARGE",
            width_mm="187.00",
            height_mm="79.00",
            keywords=["1896 $1 EDUCATIONAL", "FR 224", "EDUCATIONAL NOTE"],
            extra_specs={"popular_name": "Educational", "signature_note": "Fr. 224 is one signature variety of the 1896 $1. Fr. 225 is the other."},
        ),
        note_row(
            ref_key="us_fr_1173_1922_gold_cert",
            record_kind="BANKNOTE",
            title="1922 $10 Gold Certificate",
            series="1922",
            denomination="$10",
            friedberg_number="Fr. 1173",
            seal_color="Gold",
            size_class="LARGE",
            width_mm="187.00",
            height_mm="79.00",
            signatures=["Speelman", "White"],
            keywords=["1922 $10 GOLD CERTIFICATE", "FR 1173"],
            extra_specs={"obligation": "Gold Certificate"},
        ),
        note_row(
            ref_key="us_fr_2400_1928_10_gold",
            record_kind="BANKNOTE",
            title="1928 $10 Gold Certificate",
            series="1928",
            denomination="$10",
            friedberg_number="Fr. 2400",
            seal_color="Gold",
            signatures=["Woods", "Mellon"],
            keywords=["1928 $10 GOLD CERTIFICATE", "FR 2400"],
            extra_specs={"obligation": "Gold Certificate"},
        ),
        note_row(
            ref_key="us_fr_2402_1928_20_gold",
            record_kind="BANKNOTE",
            title="1928 $20 Gold Certificate",
            series="1928",
            denomination="$20",
            friedberg_number="Fr. 2402",
            seal_color="Gold",
            signatures=["Woods", "Mellon"],
            keywords=["1928 $20 GOLD CERTIFICATE", "FR 2402"],
            extra_specs={"obligation": "Gold Certificate"},
        ),
        note_row(
            ref_key="us_fr_2404_1928_50_gold",
            record_kind="BANKNOTE",
            title="1928 $50 Gold Certificate",
            series="1928",
            denomination="$50",
            friedberg_number="Fr. 2404",
            seal_color="Gold",
            signatures=["Woods", "Mellon"],
            keywords=["1928 $50 GOLD CERTIFICATE", "FR 2404"],
            extra_specs={"obligation": "Gold Certificate"},
        ),
        note_row(
            ref_key="us_fr_2405_1928_100_gold",
            record_kind="BANKNOTE",
            title="1928 $100 Gold Certificate",
            series="1928",
            denomination="$100",
            friedberg_number="Fr. 2405",
            seal_color="Gold",
            signatures=["Woods", "Mellon"],
            keywords=["1928 $100 GOLD CERTIFICATE", "FR 2405"],
            extra_specs={"obligation": "Gold Certificate"},
        ),
        note_row(
            ref_key="us_fr_1501_1928_2_us_note",
            record_kind="BANKNOTE",
            title="1928 $2 United States Note",
            series="1928",
            denomination="$2",
            friedberg_number="Fr. 1501",
            seal_color="Red",
            signatures=["Tate", "Mellon"],
            keywords=["1928 $2 RED SEAL", "FR 1501"],
            extra_specs={"obligation": "United States Note", "portrait": "Thomas Jefferson"},
        ),
        note_row(
            ref_key="us_fr_1525_1928_5_us_note",
            record_kind="BANKNOTE",
            title="1928 $5 United States Note",
            series="1928",
            denomination="$5",
            friedberg_number="Fr. 1525",
            seal_color="Red",
            signatures=["Tate", "Mellon"],
            keywords=["1928 $5 RED SEAL", "FR 1525"],
            extra_specs={"obligation": "United States Note"},
        ),
        note_row(
            ref_key="us_fr_1513_1963_2_us_note",
            record_kind="BANKNOTE",
            title="1963 $2 United States Note",
            series="1963",
            denomination="$2",
            friedberg_number="Fr. 1513",
            seal_color="Red",
            keywords=["1963 $2 RED SEAL", "FR 1513"],
            extra_specs={"obligation": "United States Note", "index_note": "Last red-seal $2 before the 1976 Federal Reserve Note."},
        ),
        note_row(
            ref_key="us_fr_1900_1963_1_frn",
            record_kind="BANKNOTE",
            title="1963 $1 Federal Reserve Note",
            series="1963",
            denomination="$1",
            friedberg_number="Fr. 1900",
            seal_color="Green",
            keywords=["1963 $1 FRN", "FR 1900", "FIRST SMALL $1 FEDERAL RESERVE NOTE"],
            extra_specs={
                "districts": list("ABCDEFGHIJKL"),
                "friedberg_form": "Fr. 1900 with a district letter, for example Fr. 1900-B",
                "signatures_typical": ["Granahan", "Dillon"],
            },
        ),
        note_row(
            ref_key="world_pick_ca_1954_1",
            record_kind="BANKNOTE",
            country="Canada",
            title="1954 Canada $1 (Modified Portrait index stub)",
            series="1954",
            denomination="$1",
            pick_number="P-74",
            seal_color="",
            size_class="SMALL",
            keywords=["CANADA $1 1954", "PICK 74"],
            extra_specs={"index_stub": True, "review_pick_number": True},
            source_name=CURATED,
        ),
        note_row(
            ref_key="world_pick_cn_1999_1",
            record_kind="BANKNOTE",
            country="China",
            title="1999 China 1 Yuan",
            series="1999",
            denomination="1 Yuan",
            pick_number="P-895",
            keywords=["CHINA 1 YUAN", "PICK 895", "MAO"],
            extra_specs={"index_stub": True},
        ),
        note_row(
            ref_key="world_pick_jp_2004_1000",
            record_kind="BANKNOTE",
            country="Japan",
            title="2004 Japan 1000 Yen",
            series="2004",
            denomination="1000 Yen",
            pick_number="P-104",
            keywords=["JAPAN 1000 YEN", "PICK 104", "NOGUCHI"],
            extra_specs={"index_stub": True, "portrait": "Hideyo Noguchi"},
        ),
        note_row(
            ref_key="world_pick_gb_polymer_5",
            record_kind="BANKNOTE",
            country="United Kingdom",
            title="Bank of England £5 polymer (index stub)",
            series="Polymer",
            denomination="£5",
            pick_number="P-394",
            keywords=["UK 5 POUND", "POLYMER £5", "PICK 394"],
            extra_specs={"index_stub": True, "review_pick_number": True},
        ),
        note_row(
            ref_key="world_pick_au_1992_5",
            record_kind="BANKNOTE",
            country="Australia",
            title="Australia $5 polymer (index stub)",
            series="1992",
            denomination="$5",
            pick_number="P-50",
            keywords=["AUSTRALIA $5", "PICK 50", "POLYMER"],
            extra_specs={"index_stub": True, "review_pick_number": True},
        ),
        note_row(
            ref_key="world_pick_ch_10_francs",
            record_kind="BANKNOTE",
            country="Switzerland",
            title="Switzerland 10 Francs (index stub)",
            series="8th series",
            denomination="10 Francs",
            pick_number="P-53",
            keywords=["SWITZERLAND 10 FRANCS", "PICK 53"],
            extra_specs={"index_stub": True, "review_pick_number": True},
        ),
    ]
    friedberg.extend(additions)

    star_additions = [
        note_row(
            ref_key="us_star_fr_1500_1928_1",
            record_kind="STAR_RUN",
            title="1928 $1 United States Note Star (Fr. 1500*)",
            series="1928",
            denomination="$1",
            friedberg_number="Fr. 1500*",
            seal_color="Red",
            print_run_size=8000,
            is_scarce_run=True,
            keywords=["1928 $1 STAR", "FR 1500 STAR", "RED SEAL STAR"],
            extra_specs={"scarcity_rank": "RARE", "release_note": "The star notes of this series were released in Puerto Rico."},
        ),
        note_row(
            ref_key="us_star_fr_1603_1928c",
            record_kind="STAR_RUN",
            title="1928C $1 Silver Certificate Star (Fr. 1603*)",
            series="1928C",
            denomination="$1",
            friedberg_number="Fr. 1603*",
            seal_color="Blue",
            is_scarce_run=True,
            keywords=["1928C STAR", "FR 1603 STAR"],
            extra_specs={"scarcity_rank": "SCARCE", "serial_note": "Exact serial block is not restated here. Match on series, blue seal, and star suffix."},
        ),
        note_row(
            ref_key="us_star_fr_1605_1928e",
            record_kind="STAR_RUN",
            title="1928E $1 Silver Certificate Star (Fr. 1605*)",
            series="1928E",
            denomination="$1",
            friedberg_number="Fr. 1605*",
            seal_color="Blue",
            is_scarce_run=True,
            keywords=["1928E STAR", "FR 1605 STAR"],
            extra_specs={"scarcity_rank": "RARE"},
        ),
        note_row(
            ref_key="us_star_fr_2300_hawaii",
            record_kind="STAR_RUN",
            title="1935A $1 Hawaii Star (Fr. 2300*)",
            series="1935A",
            denomination="$1",
            friedberg_number="Fr. 2300*",
            seal_color="Brown",
            is_scarce_run=True,
            keywords=["HAWAII STAR", "FR 2300 STAR"],
            extra_specs={"overprint": "HAWAII", "scarcity_rank": "SCARCE"},
        ),
        note_row(
            ref_key="us_star_fr_2306_north_africa",
            record_kind="STAR_RUN",
            title="1935A $1 North Africa Star (Fr. 2306*)",
            series="1935A",
            denomination="$1",
            friedberg_number="Fr. 2306*",
            seal_color="Yellow",
            is_scarce_run=True,
            keywords=["NORTH AFRICA STAR", "FR 2306 STAR", "YELLOW SEAL STAR"],
            extra_specs={"scarcity_rank": "SCARCE"},
        ),
        note_row(
            ref_key="us_star_fr_1513_1963_2",
            record_kind="STAR_RUN",
            title="1963 $2 United States Note Star",
            series="1963",
            denomination="$2",
            friedberg_number="Fr. 1513*",
            seal_color="Red",
            is_scarce_run=True,
            keywords=["1963 $2 STAR", "RED SEAL $2 STAR"],
            extra_specs={"scarcity_rank": "SCARCE"},
        ),
        note_row(
            ref_key="us_star_fr_1528_1953_2",
            record_kind="STAR_RUN",
            title="1953 $2 United States Note Star",
            series="1953",
            denomination="$2",
            friedberg_number="Fr. 1509*",
            seal_color="Red",
            is_scarce_run=True,
            keywords=["1953 $2 STAR", "RED SEAL STAR"],
            extra_specs={"scarcity_rank": "BETTER", "friedberg_note": "Fr. 1509 is the 1953 $2 United States Note. The star is Fr. 1509*."},
        ),
        note_row(
            ref_key="us_star_2003a_2_frn",
            record_kind="STAR_RUN",
            title="2003A $2 Federal Reserve Star Note",
            series="2003A",
            denomination="$2",
            seal_color="Green",
            is_scarce_run=True,
            keywords=["2003A $2 STAR", "TWO DOLLAR STAR"],
            extra_specs={
                "scarcity_rank": "SCARCE",
                "serial_note": "Several districts were printed in short star runs. Match series 2003A, $2, and a star suffix. Serial blocks are not invented here.",
            },
        ),
        note_row(
            ref_key="us_star_2009_100_early",
            record_kind="STAR_RUN",
            title="2009 $100 Federal Reserve Star Note (early small runs)",
            series="2009",
            denomination="$100",
            seal_color="Green",
            is_scarce_run=True,
            keywords=["2009 $100 STAR", "COLORIZED $100 STAR"],
            extra_specs={
                "scarcity_rank": "DISTRICT_DEPENDENT",
                "serial_note": "Some districts of the 2009 $100 star were short runs. Confirm the district before treating a note as scarce.",
            },
        ),
        note_row(
            ref_key="us_star_2013_5_small_runs",
            record_kind="STAR_RUN",
            title="2013 $5 Federal Reserve Star Note (small district runs)",
            series="2013",
            denomination="$5",
            seal_color="Green",
            print_run_size=640000,
            is_scarce_run=True,
            keywords=["2013 $5 STAR", "FIVE DOLLAR STAR"],
            extra_specs={
                "scarcity_rank": "SCARCE",
                "print_run_note": "640,000 is a best-known small-run size cited for scarce 2013 $5 star blocks, not every district.",
            },
        ),
        note_row(
            ref_key="us_star_2017a_1_small_runs",
            record_kind="STAR_RUN",
            title="2017A $1 Federal Reserve Star Note (small district runs)",
            series="2017A",
            denomination="$1",
            seal_color="Green",
            is_scarce_run=True,
            keywords=["2017A $1 STAR", "SERIES 2017A STAR"],
            extra_specs={"scarcity_rank": "DISTRICT_DEPENDENT", "serial_note": "Match series, district, and star. Not every 2017A star block is scarce."},
        ),
    ]
    stars.extend(star_additions)

    gold_oz = {
        "1/4": "0.000250",
        "1/2": "0.000500",
        "1": "0.001000",
        "2": "0.002000",
        "5": "0.005000",
        "10": "0.010000",
        "25": "0.025000",
        "50": "0.050000",
        "100": "0.100000",
    }
    states = [
        ("utah", "Utah", 2019, ["1", "5", "10", "25", "50"], "Full series. The 2019 1 Goldback alpha issue is goldback_utah_alpha_1."),
        ("nevada", "Nevada", 2020, ["1", "5", "10", "25", "50"], ""),
        ("new_hampshire", "New Hampshire", 2020, ["1", "5", "10", "25", "50"], "Some compilations date the public release to 2021."),
        ("wyoming", "Wyoming", 2022, ["1", "5", "10", "25", "50"], "Alpha series state."),
        ("south_dakota", "South Dakota", 2023, ["1", "5", "10", "25", "50"], ""),
        ("florida", "Florida", 2025, ["1/2", "1", "2", "5", "10", "25", "50", "100"], "Extended denomination set including the 100."),
        ("oklahoma", "Oklahoma", 2025, ["1/2", "1", "2", "5", "10", "25", "50", "100"], ""),
        ("arizona", "Arizona", 2025, ["1/2", "1", "2", "5", "10", "25", "50", "100"], ""),
        ("idaho", "Idaho", 2026, ["1/4", "1/2", "1", "2", "5", "10", "25", "50", "100"], "The issuer later discontinued new 100 Goldback production."),
        ("california", "California", 2026, ["1/4", "1", "5"], "Limited early release, not a full denomination set."),
    ]
    for slug, name, year, denoms, note in states:
        for denom in denoms:
            if slug == "utah" and denom == "1":
                continue
            ref = f"goldback_{slug}_{denom.replace('/', '_')}"
            row = note_row(
                ref_key=ref,
                record_kind="GOLDBACK",
                title=f"{year} {name} {denom} Goldback",
                series=f"{name} Goldback",
                denomination=f"{denom} Goldback",
                seal_color="Gold",
                size_class="GOLDBACK",
                width_mm="117.00",
                height_mm="66.00",
                keywords=[f"{name.upper()} GOLDBACK", f"{denom} GOLDBACK", "AURUM"],
                extra_specs={
                    "state": name,
                    "first_year": year,
                    "fine_gold_ozt": gold_oz[denom],
                    "purity": "0.999900",
                    "gold_formula": "denomination / 1000 troy ounces of 24k gold for whole denominations",
                    "manufacturer": "Valaurum vacuum-deposited gold",
                    "series_note": note,
                    "size_note": "117 x 66 mm follows the seeded 1 Goldback size. Gold weight is the spec that resolves the denomination.",
                },
            )
            if denom == "100":
                row["extra_specs"]["production_status"] = "100 Goldback production was later discontinued. Existing notes remain."
            if slug == "california":
                row["extra_specs"]["limited_early_release"] = True
            goldbacks.append(row)
    return friedberg, stars, goldbacks


def card_row(**kwargs):
    base = {
        "release_year": None,
        "rarity": "",
        "card_finish": "",
        "card_edition": "",
        "language": "English",
        "artist": "",
        "width_mm": "63.50",
        "height_mm": "88.90",
        "thickness_pt": 35,
        "external_ids": {},
        "keywords": [],
        "extra_specs": {},
        "sync_tier": "STATIC",
        "source_name": CURATED,
    }
    base.update(kwargs)
    return base


def card_packs(root_cards: list[dict]) -> tuple[list, list]:
    iconic = [dict(c) for c in root_cards]
    iconic.extend(
        [
            card_row(
                ref_key="sports_fleer_1986_57_jordan",
                card_game="Sports — Basketball",
                set_name="1986-87 Fleer",
                set_code="1986F",
                card_number="57",
                card_name="Michael Jordan (Rookie Card)",
                release_year=1986,
                rarity="Rookie Card (RC)",
                card_finish="Base",
                card_edition="Fleer Basketball",
                artist="Fleer",
                keywords=["MICHAEL JORDAN 57", "1986 FLEER JORDAN", "JORDAN ROOKIE"],
                extra_specs={"rookie_card": True, "is_high_counterfeit_risk": True},
            ),
            card_row(
                ref_key="sports_topps_1952_311_mantle",
                card_game="Sports — Baseball",
                set_name="1952 Topps",
                set_code="1952T",
                card_number="311",
                card_name="Mickey Mantle",
                release_year=1952,
                rarity="Base",
                card_finish="Base",
                card_edition="Topps",
                artist="Topps",
                keywords=["MICKEY MANTLE 311", "1952 TOPPS MANTLE"],
                extra_specs={"is_high_counterfeit_risk": True, "high_number": True},
            ),
            card_row(
                ref_key="sports_ud_1989_1_griffey",
                card_game="Sports — Baseball",
                set_name="1989 Upper Deck",
                set_code="1989UD",
                card_number="1",
                card_name="Ken Griffey Jr. (Rookie Card)",
                release_year=1989,
                rarity="Rookie Card (RC)",
                card_finish="Base",
                artist="Upper Deck",
                keywords=["GRIFFEY JR 1", "1989 UPPER DECK GRIFFEY", "GRIFFEY ROOKIE"],
                extra_specs={"rookie_card": True, "is_high_counterfeit_risk": True},
            ),
            card_row(
                ref_key="sports_topps_chrome_2003_111_lebron",
                card_game="Sports — Basketball",
                set_name="2003-04 Topps Chrome",
                set_code="2003TC",
                card_number="111",
                card_name="LeBron James (Rookie Card)",
                release_year=2003,
                rarity="Rookie Card (RC)",
                card_finish="Base / Refractor",
                artist="Topps",
                keywords=["LEBRON JAMES 111", "2003 TOPPS CHROME LEBRON", "LEBRON ROOKIE"],
                extra_specs={"rookie_card": True, "is_high_counterfeit_risk": True},
            ),
            card_row(
                ref_key="sports_opc_1979_18_gretzky",
                card_game="Sports — Hockey",
                set_name="1979-80 O-Pee-Chee",
                set_code="1979OPC",
                card_number="18",
                card_name="Wayne Gretzky (Rookie Card)",
                release_year=1979,
                rarity="Rookie Card (RC)",
                card_finish="Base",
                artist="O-Pee-Chee",
                keywords=["GRETZKY 18", "1979 OPC GRETZKY", "GRETZKY ROOKIE"],
                extra_specs={"rookie_card": True, "is_high_counterfeit_risk": True},
            ),
            card_row(
                ref_key="pokemon_base_2_102",
                card_game="Pokémon",
                set_name="Base Set",
                set_code="BS",
                card_number="2/102",
                card_name="Blastoise",
                release_year=1999,
                rarity="Holo Rare",
                card_finish="Holo",
                card_edition="1st Edition / Shadowless / Unlimited",
                artist="Mitsuhiro Arita",
                external_ids={"pokemon_tcg_id": "base1-2"},
                keywords=["BLASTOISE 2/102", "BASE SET BLASTOISE"],
                extra_specs={"hp": 100, "sub_types": ["Stage 2"]},
            ),
            card_row(
                ref_key="pokemon_base_15_102",
                card_game="Pokémon",
                set_name="Base Set",
                set_code="BS",
                card_number="15/102",
                card_name="Venusaur",
                release_year=1999,
                rarity="Holo Rare",
                card_finish="Holo",
                card_edition="1st Edition / Shadowless / Unlimited",
                artist="Mitsuhiro Arita",
                external_ids={"pokemon_tcg_id": "base1-15"},
                keywords=["VENUSAUR 15/102", "BASE SET VENUSAUR"],
                extra_specs={"hp": 100, "sub_types": ["Stage 2"]},
            ),
            card_row(
                ref_key="mtg_alpha_ancestral_recall",
                card_game="Magic: The Gathering",
                set_name="Limited Edition Alpha",
                set_code="LEA",
                card_number="48",
                card_name="Ancestral Recall",
                release_year=1993,
                rarity="Rare",
                card_finish="Non-Foil",
                card_edition="Alpha",
                keywords=["ANCESTRAL RECALL", "ALPHA ANCESTRAL RECALL", "POWER NINE"],
                extra_specs={"power_nine": True, "is_high_counterfeit_risk": True, "type_line": "Instant"},
            ),
        ]
    )
    indexes = [
        ("set_index_pokemon_base", "Pokémon", "Base Set", "base1", 1999, {"also_known_as": "BS"}),
        ("set_index_pokemon_base2", "Pokémon", "Base Set 2", "base2", 2000, {}),
        ("set_index_pokemon_jungle", "Pokémon", "Jungle", "base3", 1999, {"also_known_as": "JU"}),
        ("set_index_mtg_lea", "Magic: The Gathering", "Limited Edition Alpha", "lea", 1993, {}),
        ("set_index_mtg_leb", "Magic: The Gathering", "Limited Edition Beta", "leb", 1993, {}),
        ("set_index_mtg_2ed", "Magic: The Gathering", "Unlimited Edition", "2ed", 1993, {}),
        ("set_index_mtg_3ed", "Magic: The Gathering", "Revised Edition", "3ed", 1994, {}),
        ("set_index_ygo_lob", "Yu-Gi-Oh!", "Legend of Blue Eyes White Dragon", "LOB", 2002, {}),
        ("set_index_lorcana_tfc", "Disney Lorcana", "The First Chapter", "TFC", 2023, {}),
        ("set_index_sports_1952_topps", "Sports — Baseball", "1952 Topps", "1952T", 1952, {}),
        ("set_index_sports_1986_fleer", "Sports — Basketball", "1986-87 Fleer", "1986F", 1986, {}),
        ("set_index_sports_2011_topps_update", "Sports — Baseball", "2011 Topps Update", "2011TU", 2011, {}),
    ]
    index_rows = []
    for ref, game, name, code, year, extra in indexes:
        width, height = ("59.00", "86.00") if game.startswith("Yu-Gi") else ("63.50", "88.90")
        index_rows.append(
            card_row(
                ref_key=ref,
                card_game=game,
                set_name=name,
                set_code=code,
                card_number="SET_INDEX",
                card_name=name,
                release_year=year,
                rarity="Set index",
                card_edition="Index stub",
                width_mm=width,
                height_mm=height,
                external_ids={"set_code": code},
                keywords=[name.upper(), code.upper(), "SET INDEX"],
                extra_specs={"index_only": True, "no_price_grid": True, **extra},
            )
        )
    return iconic, index_rows


def assert_counts(packs: dict[str, list]) -> None:
    expectations = {
        "numismatics/us_morgan_dollars.json": 101,  # 96 classic + 5 of 2021
        "numismatics/us_peace_dollars.json": 26,  # 24 + melted 1964-D + 2021
        "numismatics/us_mercury_dimes.json": 77,
        "numismatics/us_buffalo_nickels.json": 64,
        "numismatics/us_walking_halves.json": 65,
        "numismatics/us_franklin_halves.json": 35,
        "numismatics/us_standing_liberty_quarters.json": 37,
        "numismatics/us_washington_quarters.json": 84,  # 83 silver + clad type
        "numismatics/us_roosevelt_dimes.json": 49,  # 48 silver + clad type
    }
    for name, count in expectations.items():
        got = len(packs[name])
        if got != count:
            raise SystemExit(f"{name}: expected {count} rows, got {got}")
    keys = []
    for name, rows in packs.items():
        if not name.startswith("numismatics/"):
            continue
        for row in rows:
            keys.append((row["ref_key"], name))
    seen = {}
    for key, name in keys:
        if key in seen:
            raise SystemExit(f"Duplicate ref_key {key} in {seen[key]} and {name}")
        seen[key] = name
    required_parents = []
    for row in packs["numismatics/varieties_major.json"]:
        parent = row["extra_specs"].get("parent_ref_key")
        required_parents.append(parent)
        if parent not in seen:
            raise SystemExit(f"Missing parent {parent} for {row['ref_key']}")
    must = {
        "us_morgan_1893_s": (100000, True),
        "us_lincoln_1909_s_vdb": (484000, True),
        "us_mercury_1916_d": (264000, True),
        "us_washington_1932_d": (436800, True),
        "us_washington_1932_s": (408000, True),
        "us_walking_1921_d": (208000, True),
        "us_kennedy_1970_d": (2150000, True),
        "us_slq_1916_type1": (52000, True),
        "us_peace_1928": (360649, True),
        "us_buffalo_1913_s_type2": (1209000, True),
    }
    by_key = {k: None for k, _ in keys}
    for rows in packs.values():
        for row in rows:
            if row.get("ref_key") in must and "mintage" in row:
                by_key[row["ref_key"]] = row
    for key, (mintage, is_key) in must.items():
        row = by_key[key]
        if row is None or row["mintage"] != mintage or row["is_key_date"] is not is_key:
            raise SystemExit(f"Key check failed for {key}: {row}")
    for name, rows in packs.items():
        for row in rows:
            source = row.get("source_name") or ""
            if source not in ALLOWED_SOURCES:
                raise SystemExit(f"Bad source_name on {row.get('ref_key')} in {name}: {source!r}")


def write_readme() -> None:
    text = """# Static reference fixture packs

Versioned JSON packs for the Stacker Stash catalog. Each file is a JSON array of rows shaped like the matching static spec (`StaticNumismaticSpec`, `StaticBanknoteSpec`, or `StaticCardSpec`).

Packs are additive. The root files in the parent directory (`numismatics.json`, `banknotes.json`, `trading_cards.json`, `grading_reference.json`) stay as the original demo seed. Repeated bullion, banknote, and iconic-card `ref_key`s are copied unchanged, so an upsert of those keys is a no-op. The three famous coin keys that already exist in `numismatics.json` (`us_morgan_1893_s`, `us_lincoln_1909_s_vdb`, `us_mercury_1916_d`) keep the root title, keywords, catalog numbers, diagnostics, and physical specs, and add series notes. Their `source_name` is `US_MINT_PUBLISHED`. New date, mint, variety, and type rows use new keys.

## Layout

`manifest.json` lists every pack with a domain and a coverage tier:

- `CORE` — required US date and mint series, American Silver Eagle years, Friedberg core notes, and the Goldback state matrix
- `EXTENDED` — major varieties, sovereign bullion and vintage hallmarks, scarce star runs
- `INDEX` — durable card set stubs (`card_number` `SET_INDEX`) plus a few world Pick stubs inside the Friedberg pack

Every row has a non-empty `source_name`:

- `US_MINT_PUBLISHED` — Mint production or Mint sales figures
- `STACKER_STASH_CURATED` — hand-maintained figures, estimates, or reconciled totals
- `STATIC_SEED` — rows copied from the original demo fixtures

Physical specs for the silver classics follow the standard coin: Morgan and Peace 26.73 g, 38.1 mm, 90% silver; Mercury and Roosevelt dimes 2.50 g, 17.9 mm; Buffalo nickel 5.00 g, 21.2 mm; halves 12.50 g and 30.6 mm at 90% (Kennedy 1965–1970 is 40% silver, 11.50 g, 0.14792 oz fine); quarters 6.25 g, 24.3 mm; Lincoln wheat cents 3.11 g, 19.05 mm, 95% copper, with 1943 zinc-coated steel at 2.70 g.

## Seed command

From `backend/`:

```bash
python manage.py seed_static_reference --tier=seed
```

That command currently loads the four root JSON files via `seed_static_reference_catalog()`. It does not walk this `packs/` directory yet. When the pack loader is wired, it should read `manifest.json`, upsert each array by `ref_key`, and log per-domain counts. Re-running that upsert is safe: the same `ref_key` updates the same row.

Regenerate these JSON files after editing the tables:

```bash
python backend/apps/catalog/fixtures/reference/packs/_generate_packs.py
```

Lincoln wheat mintages are read from `_sources/lincoln_wheat_1909_1958.csv` (Bureau of the Mint pamphlet figures, with the 1909 VDB split and 1943 steel composition). Famous key dates called out in the packs include the 1893-S Morgan (100,000), 1889-CC, 1895 proof-only Philadelphia dollar, 1909-S VDB (484,000), and 1916-D Mercury dime (264,000).

The root demo key `us_fr_1600_1928_red_seal` labels Friedberg 1600 as a red-seal United States Note. In the Friedberg numbering, Fr. 1600 is the 1928 $1 silver certificate and Fr. 1500 is the red-seal $1. This pack adds `us_fr_1600_1928_silver_cert` and `us_fr_1500_1928_us_note` and leaves the root file unchanged.
"""
    (ROOT / "README.md").write_text(text, encoding="utf-8")


def main() -> None:
    root_num = load_json(REFERENCE / "numismatics.json")
    root_by_key = {row["ref_key"]: row for row in root_num}
    root_notes = load_json(REFERENCE / "banknotes.json")
    root_cards = load_json(REFERENCE / "trading_cards.json")

    packs: dict[str, list] = {}
    common = dict(root_by_key=root_by_key)

    morgan = annotate_series(from_table(
        MORGAN, prefix="us_morgan", series="Morgan Dollar", denomination="$1",
        preset="dollar90", keyword_labels=("MORGAN", "MORGAN DOLLAR"),
        secondary=["MORGAN", "ONE DOLLAR"], **common,
    ))
    classic = [r for r in morgan if r["year_start"] < 2021]
    if len(classic) != 96:
        raise SystemExit(f"Morgan classic count {len(classic)}")
    morgan.extend(morgan_modern())
    packs["numismatics/us_morgan_dollars.json"] = morgan

    peace = annotate_series(from_table(
        PEACE, prefix="us_peace", series="Peace Dollar", denomination="$1",
        preset="dollar90", keyword_labels=("PEACE", "PEACE DOLLAR"),
        secondary=["PEACE DOLLAR", "ONE DOLLAR"], **common,
    ))
    packs["numismatics/us_peace_dollars.json"] = peace

    packs["numismatics/us_mercury_dimes.json"] = annotate_series(from_table(
        MERCURY, prefix="us_mercury", series="Mercury Dime", denomination="10 Cents",
        preset="dime90", keyword_labels=("MERCURY", "MERCURY DIME"),
        secondary=["WINGED LIBERTY", "DIME"], **common,
    ))
    packs["numismatics/us_buffalo_nickels.json"] = annotate_series(from_table(
        BUFFALO, prefix="us_buffalo", series="Buffalo Nickel", denomination="5 Cents",
        preset="nickel", keyword_labels=("BUFFALO", "BUFFALO NICKEL"),
        secondary=["INDIAN HEAD NICKEL", "FIVE CENTS"], **common,
    ))
    packs["numismatics/us_walking_halves.json"] = annotate_series(from_table(
        WALKING, prefix="us_walking", series="Walking Liberty Half Dollar", denomination="50 Cents",
        preset="half90", keyword_labels=("WALKING LIBERTY", "HALF DOLLAR"),
        secondary=["WALKING LIBERTY HALF"], **common,
    ))
    packs["numismatics/us_franklin_halves.json"] = annotate_series(from_table(
        FRANKLIN, prefix="us_franklin", series="Franklin Half Dollar", denomination="50 Cents",
        preset="half90", keyword_labels=("FRANKLIN", "HALF DOLLAR"),
        secondary=["FRANKLIN HALF", "LIBERTY BELL"], **common,
    ))
    kennedy = annotate_series(from_table(
        KENNEDY, prefix="us_kennedy", series="Kennedy Half Dollar", denomination="50 Cents",
        preset="half90", keyword_labels=("KENNEDY", "HALF DOLLAR"),
        secondary=["KENNEDY HALF"], **common,
    ))
    kennedy.append(clad_type_row(
        "us_kennedy_clad_circulation",
        "Kennedy Half Dollar copper-nickel clad (1971 onward)",
        "Kennedy Half Dollar",
        "50 Cents",
        "halfclad",
        1971,
        2026,
        {"composition_role": "Circulation clad half after the 40% silver years.", "bicentennial_reverse": "1975-1976 coins are dated 1776-1976."},
        ("CLAD KENNEDY", "KENNEDY HALF"),
        ["KENNEDY HALF", "CLAD"],
    ))
    kennedy.append(clad_type_row(
        "us_kennedy_bicentennial_clad",
        "1776-1976 Kennedy Half Dollar Bicentennial clad",
        "Kennedy Half Dollar",
        "50 Cents",
        "halfclad",
        1976,
        1976,
        {"reverse": "Independence Hall", "dated": "1776-1976", "silver_clad_collector_issue": "A 40% silver collector issue also exists."},
        ("BICENTENNIAL HALF", "1776-1976"),
        ["KENNEDY HALF"],
    ))
    kennedy.append(clad_type_row(
        "us_kennedy_silver_proof",
        "Kennedy Half Dollar silver proof (1992 onward)",
        "Kennedy Half Dollar",
        "50 Cents",
        "half90",
        1992,
        2026,
        {"finish": "Proof", "composition_note": "90% silver proofs from 1992. From 2019 the silver proof half is .999 fine."},
        ("SILVER PROOF KENNEDY", "KENNEDY HALF"),
        ["PROOF HALF"],
    ))
    packs["numismatics/us_kennedy_halves.json"] = kennedy

    washington = annotate_series(from_table(
        WASHINGTON, prefix="us_washington", series="Washington Quarter", denomination="25 Cents",
        preset="quarter90", keyword_labels=("WASHINGTON QUARTER", "QUARTER"),
        secondary=["WASHINGTON QUARTER", "SILVER QUARTER"], **common,
    ))
    pcgs = {"us_washington_1932": "5794", "us_washington_1932_d": "5795", "us_washington_1932_s": "5796"}
    for row in washington:
        if row["ref_key"] in pcgs:
            row["catalog_numbers"]["PCGS"] = pcgs[row["ref_key"]]
    washington.append(clad_type_row(
        "us_washington_clad_eagle",
        "Washington Quarter copper-nickel clad (eagle reverse, 1965-1998)",
        "Washington Quarter",
        "25 Cents",
        "quarterclad",
        1965,
        1998,
        {"composition_role": "Clad eagle-reverse quarter after the 1932-1964 silver years. State quarters begin in 1999."},
        ("CLAD QUARTER", "WASHINGTON QUARTER"),
        ["WASHINGTON QUARTER"],
    ))
    packs["numismatics/us_washington_quarters.json"] = washington

    slq = annotate_series(from_table(
        SLQ, prefix="us_slq", series="Standing Liberty Quarter", denomination="25 Cents",
        preset="quarter90", keyword_labels=("STANDING LIBERTY", "QUARTER"),
        secondary=["STANDING LIBERTY QUARTER"], **common,
    ))
    for row in slq:
        if row["ref_key"] == "us_slq_1916_type1":
            row["catalog_numbers"]["PCGS"] = "5704"
    packs["numismatics/us_standing_liberty_quarters.json"] = slq

    roosevelt = annotate_series(from_table(
        ROOSEVELT, prefix="us_roosevelt", series="Roosevelt Dime", denomination="10 Cents",
        preset="dime90", keyword_labels=("ROOSEVELT DIME", "DIME"),
        secondary=["ROOSEVELT DIME", "SILVER DIME"], **common,
    ))
    roosevelt.append(clad_type_row(
        "us_roosevelt_clad",
        "Roosevelt Dime copper-nickel clad (1965 onward)",
        "Roosevelt Dime",
        "10 Cents",
        "dimeclad",
        1965,
        2026,
        {"composition_role": "Clad dime after the 1946-1964 silver years."},
        ("CLAD DIME", "ROOSEVELT DIME"),
        ["ROOSEVELT DIME"],
    ))
    packs["numismatics/us_roosevelt_dimes.json"] = roosevelt

    lincoln = lincoln_wheat(root_by_key) + lincoln_memorial_hosts()
    packs["numismatics/us_lincoln_cents.json"] = lincoln
    packs["numismatics/us_ase_years.json"] = ase_year_rows()
    packs["numismatics/varieties_major.json"] = varieties()
    packs["numismatics/bullion_and_hallmarks.json"] = bullion_rows(root_num)

    fr, stars, golds = banknote_packs(root_notes)
    packs["banknotes/us_friedberg_core.json"] = fr
    packs["banknotes/us_star_runs.json"] = stars
    packs["banknotes/goldbacks.json"] = golds
    iconic, indexes = card_packs(root_cards)
    packs["cards/iconic_seeds.json"] = iconic
    packs["cards/set_index_seeds.json"] = indexes

    assert_counts(packs)

    manifest_rows = []
    tiers = {
        "numismatics/us_morgan_dollars.json": ("us_coins", "CORE", "Morgan Dollar date and mint, plus 2021 privy issues"),
        "numismatics/us_peace_dollars.json": ("us_coins", "CORE", "Peace Dollar 1921-1935, 2021, and the melted 1964-D"),
        "numismatics/us_mercury_dimes.json": ("us_coins", "CORE", "Mercury dime 1916-1945"),
        "numismatics/us_buffalo_nickels.json": ("us_coins", "CORE", "Buffalo nickel 1913-1938 including 1913 types"),
        "numismatics/us_walking_halves.json": ("us_coins", "CORE", "Walking Liberty half 1916-1947 including 1917 mint-mark move"),
        "numismatics/us_franklin_halves.json": ("us_coins", "CORE", "Franklin half 1948-1963"),
        "numismatics/us_kennedy_halves.json": ("us_coins", "CORE", "Kennedy 1964-1970 silver plus clad type rows"),
        "numismatics/us_washington_quarters.json": ("us_coins", "CORE", "Washington quarter silver 1932-1964 plus clad type"),
        "numismatics/us_standing_liberty_quarters.json": ("us_coins", "CORE", "Standing Liberty quarter 1916-1930"),
        "numismatics/us_roosevelt_dimes.json": ("us_coins", "CORE", "Roosevelt silver 1946-1964 plus clad type"),
        "numismatics/us_lincoln_cents.json": ("us_coins", "CORE", "Lincoln wheat 1909-1958 plus memorial hosts and type rows"),
        "numismatics/us_ase_years.json": ("bullion", "CORE", "American Silver Eagle bullion years 1986-2025"),
        "numismatics/varieties_major.json": ("varieties", "EXTENDED", "Major varieties and famous errors"),
        "numismatics/bullion_and_hallmarks.json": ("bullion", "EXTENDED", "Sovereign bullion fractionals and vintage hallmarks"),
        "banknotes/us_friedberg_core.json": ("banknotes", "CORE", "Friedberg core plus a few world Pick stubs"),
        "banknotes/us_star_runs.json": ("star_runs", "EXTENDED", "Scarce star notes and the seeded 2013 $1 B run"),
        "banknotes/goldbacks.json": ("goldbacks", "CORE", "Goldback state and denomination matrix"),
        "cards/iconic_seeds.json": ("cards", "CORE", "Curated iconic cards, including the original demo seeds"),
        "cards/set_index_seeds.json": ("cards", "INDEX", "Durable set-index stubs"),
    }
    for rel, rows in packs.items():
        domain, tier, summary = tiers[rel]
        model = "StaticCardSpec" if rel.startswith("cards/") else (
            "StaticBanknoteSpec" if rel.startswith("banknotes/") else "StaticNumismaticSpec"
        )
        dump(ROOT / rel, rows)
        manifest_rows.append({
            "file": rel,
            "domain": domain,
            "tier": tier,
            "record_model": model,
            "row_count": len(rows),
            "summary": summary,
        })
    manifest = {
        "version": 1,
        "description": "Versioned Stacker Stash static reference packs. Upsert by ref_key. Root fixture files remain in the parent directory.",
        "source_names": sorted(ALLOWED_SOURCES),
        "packs": manifest_rows,
    }
    dump(ROOT / "manifest.json", manifest)
    write_readme()
    print(f"{'rows':>6}  file")
    total = 0
    for item in manifest_rows:
        print(f"{item['row_count']:6d}  {item['file']}  [{item['tier']}]")
        total += item["row_count"]
    print(f"{total:6d}  TOTAL")


if __name__ == "__main__":
    main()
