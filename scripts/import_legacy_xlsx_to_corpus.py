#!/usr/bin/env python3
"""One-time maintainer migration script: Inputs/*.xlsx -> data/corpus/*.csv & manifest.yaml.

Reads the 15 legacy Excel workbooks in Inputs/ (stdlib only, no openpyxl),
repairs every known unquoted-comma shift, Excel auto-date fraction, header
mismatch, scientific-notation float, and factual math defect, strips all static
USD price columns, and writes clean, human-readable, PR-friendly CSV/YAML files
under data/corpus/ with explicit source_name and license provenance.

After this migration, scripts/compile_static_corpus.py reads ONLY data/corpus/
so CI and open-source contributors never need private Inputs/*.xlsx files.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
INPUTS_DIR = ROOT / "Inputs"
CORPUS_DIR = ROOT / "data" / "corpus"
PACKS_DIR = ROOT / "backend" / "apps" / "catalog" / "fixtures" / "reference" / "packs"

XLSX_NS = {
    "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "pkgrel": "http://schemas.openxmlformats.org/package/2006/relationships",
}
EXCEL_EPOCH = dt.date(1899, 12, 30)

SCHEMA_VERSION = "2.0.0"
BUNDLE_VERSION = "2026.12.24"

WORKBOOK_MATCHERS: list[tuple[str, str]] = [
    ("Master Static Knowledge Corpus", "master"),
    ("Extended Static Corpus", "extended"),
    ("Part 3 ", "part3"),
    ("Part 4 ", "part4"),
    ("Part 5 ", "part5"),
    ("Part 6 ", "part6"),
    ("Part 7 ", "part7"),
    ("Part 8 ", "part8"),
    ("Part 9 ", "part9"),
    ("Part 10 ", "part10"),
    ("Part 11 ", "part11"),
    ("Part 12 ", "part12"),
    ("Part 13 ", "part13"),
    ("Part 14 ", "part14"),
    ("Part 15 ", "part15"),
]

# Complete 13-grader canonical slab and barcode rules (clean-room structural facts).
SLAB_AND_BARCODE_RULES: list[dict[str, str]] = [
    {
        "service_code": "PCGS",
        "asset_class": "COIN",
        "cert_regex": r"^\d{7,9}$|^\d{3,7}\.\d{1,2}/\d{7,9}$",
        "barcode_format": "PCGS_COMPOSITE_OR_NUMERIC",
        "url_regex": r"pcgs\.com/cert/(\d{7,9})",
        "verify_url_template": "https://www.pcgs.com/cert/{cert}",
        "label_generation": "Rattler|Doily|OGH|Blue|GoldShield|NFC",
        "disambiguation_priority": "10",
        "notes": "Composite CoinNumber.Grade/CertNumber (e.g. 7226.64/12345678) uniquely identifies PCGS; plain 7-9 digit barcodes are ambiguous.",
        "source_name": "PCGS_PUBLIC_VERIFY",
        "license": "Clean-Room-Facts",
    },
    {
        "service_code": "NGC",
        "asset_class": "COIN",
        "cert_regex": r"^\d{7,8}-\d{3}$|^\d{10}$",
        "barcode_format": "HYPHENATED_NGC_PMG",
        "url_regex": r"ngccoin\.com/certlookup/(\d{7,8}(?:-\d{3})?)",
        "verify_url_template": "https://www.ngccoin.com/certlookup/{cert}/",
        "label_generation": "Fatty|EdgeView|Modern",
        "disambiguation_priority": "20",
        "notes": "Hyphenated 7-8 digit submission + 3-digit line (1234567-001) overlaps PMG; disambiguate via URL or label OCR context.",
        "source_name": "NGC_PUBLIC_VERIFY",
        "license": "Clean-Room-Facts",
    },
    {
        "service_code": "PMG",
        "asset_class": "PAPER",
        "cert_regex": r"^\d{7,8}-\d{3}$",
        "barcode_format": "HYPHENATED_NGC_PMG",
        "url_regex": r"pmgnotes\.com/certlookup/(\d{7,8}(?:-\d{3})?)",
        "verify_url_template": "https://www.pmgnotes.com/certlookup/{cert}/",
        "label_generation": "Modern|EPQ",
        "disambiguation_priority": "21",
        "notes": "Uses CCG hyphenated format shared with NGC; disambiguate to PMG when banknote/paper/PMG context is present.",
        "source_name": "PMG_PUBLIC_VERIFY",
        "license": "Clean-Room-Facts",
    },
    {
        "service_code": "PCGS_BANKNOTE",
        "asset_class": "PAPER",
        "cert_regex": r"^\d{7,9}$|^[A-Za-z0-9-]{4,24}$",
        "barcode_format": "NUMERIC_AMBIGUOUS",
        "url_regex": r"pcgs\.com/banknote/cert/([A-Za-z0-9-]+)",
        "verify_url_template": "https://www.pcgs.com/banknote/cert/{cert}",
        "label_generation": "Modern|PPQ",
        "disambiguation_priority": "25",
        "notes": "PCGS Banknote URL uniquely identifies service; numeric certs require label OCR context.",
        "source_name": "PCGS_PUBLIC_VERIFY",
        "license": "Clean-Room-Facts",
    },
    {
        "service_code": "CACG",
        "asset_class": "COIN",
        "cert_regex": r"^\d{8,10}$",
        "barcode_format": "NUMERIC_AMBIGUOUS",
        "url_regex": r"cacgrading\.com/cert/(\d{7,10})",
        "verify_url_template": "https://www.cacgrading.com/cert/{cert}",
        "label_generation": "Modern|QR",
        "disambiguation_priority": "30",
        "notes": "CAC Grading standalone slab (typically 9-digit cert with reverse QR); numeric barcodes require context.",
        "source_name": "CACG_PUBLIC_VERIFY",
        "license": "Clean-Room-Facts",
    },
    {
        "service_code": "CAC",
        "asset_class": "COIN",
        "cert_regex": r"^\d{7,10}$",
        "barcode_format": "STICKER_VERIFY",
        "url_regex": r"caccoin\.com/verify-cert/\?cert=(\d{7,10})",
        "verify_url_template": "https://www.caccoin.com/verify-cert/?cert={cert}",
        "label_generation": "GreenBean|GoldBean",
        "disambiguation_priority": "31",
        "notes": "CAC stickering verification on PCGS/NGC slabs.",
        "source_name": "CAC_PUBLIC_VERIFY",
        "license": "Clean-Room-Facts",
    },
    {
        "service_code": "ANACS",
        "asset_class": "COIN",
        "cert_regex": r"^\d{6,8}$",
        "barcode_format": "NUMERIC_6_OR_AMBIGUOUS",
        "url_regex": r"anacs\.com/Verify/CertVerification\.aspx\?cert=(\d{6,8})",
        "verify_url_template": "https://www.anacs.com/Verify/CertVerification.aspx?cert={cert}",
        "label_generation": "Soapbox|Blue|Yellow",
        "disambiguation_priority": "40",
        "notes": "Includes legacy 6-digit Soapbox and modern 7-8 digit numeric certs; numeric barcodes overlap ICG and other graders.",
        "source_name": "ANACS_PUBLIC_VERIFY",
        "license": "Clean-Room-Facts",
    },
    {
        "service_code": "ICG",
        "asset_class": "COIN",
        "cert_regex": r"^\d{6,10}$",
        "barcode_format": "NUMERIC_6_OR_AMBIGUOUS",
        "url_regex": r"icgcoin\.com/verify-coin/\?cert=(\d{6,10})",
        "verify_url_template": "https://www.icgcoin.com/verify-coin/?cert={cert}",
        "label_generation": "Modern|Intercept",
        "disambiguation_priority": "45",
        "notes": "Numeric cert format overlaps ANACS/PCGS/PSA; disambiguate via URL or label OCR context.",
        "source_name": "ICG_PUBLIC_VERIFY",
        "license": "Clean-Room-Facts",
    },
    {
        "service_code": "PSA",
        "asset_class": "CARD",
        "cert_regex": r"^\d{7,10}$",
        "barcode_format": "NUMERIC_AMBIGUOUS",
        "url_regex": r"psacard\.com/cert/(\d{7,10})",
        "verify_url_template": "https://www.psacard.com/cert/{cert}",
        "label_generation": "OldFlip|Lighthouse|Modern",
        "disambiguation_priority": "50",
        "notes": "7-10 digit Code 128 barcode; plain numeric scans MUST return candidate_services rather than assuming PSA.",
        "source_name": "PSA_PUBLIC_VERIFY",
        "license": "Clean-Room-Facts",
    },
    {
        "service_code": "BGS",
        "asset_class": "CARD",
        "cert_regex": r"^\d{7,10}$",
        "barcode_format": "NUMERIC_AMBIGUOUS",
        "url_regex": r"beckett\.com/grading/card-lookup\?[^#]*item_id=(\d{7,10})",
        "verify_url_template": "https://www.beckett.com/grading/card-lookup?item_type=BGS&item_id={cert}",
        "label_generation": "Gold|Silver|BlackLabel",
        "disambiguation_priority": "55",
        "notes": "Beckett Grading Services numeric cert (typically 9-10 digits) with 4 sub-grades.",
        "source_name": "BGS_PUBLIC_VERIFY",
        "license": "Clean-Room-Facts",
    },
    {
        "service_code": "CGC",
        "asset_class": "CARD",
        "cert_regex": r"^\d{7,10}$",
        "barcode_format": "NUMERIC_AMBIGUOUS",
        "url_regex": r"cgccards\.com/certlookup/(\d{7,10})",
        "verify_url_template": "https://www.cgccards.com/certlookup/{cert}/",
        "label_generation": "Blue|BlackPristine|Modern",
        "disambiguation_priority": "60",
        "notes": "CGC Cards numeric cert barcode (typically 9-10 digits).",
        "source_name": "CGC_PUBLIC_VERIFY",
        "license": "Clean-Room-Facts",
    },
    {
        "service_code": "SGC",
        "asset_class": "CARD",
        "cert_regex": r"^\d{7,10}$",
        "barcode_format": "NUMERIC_AMBIGUOUS",
        "url_regex": r"gosgc\.com/cert-code-lookup\?cert=(\d{7,10})",
        "verify_url_template": "https://www.gosgc.com/cert-code-lookup?cert={cert}",
        "label_generation": "Tuxedo|Modern",
        "disambiguation_priority": "65",
        "notes": "SGC tuxedo-insert card slab numeric cert (typically 7 digits).",
        "source_name": "SGC_PUBLIC_VERIFY",
        "license": "Clean-Room-Facts",
    },
    {
        "service_code": "TAG",
        "asset_class": "CARD",
        "cert_regex": r"^(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{7,10}$",
        "barcode_format": "TAG_ALNUM",
        "url_regex": r"taggrading\.com/card/([A-Za-z0-9]{7,10})",
        "verify_url_template": "https://my.taggrading.com/card/{cert}",
        "label_generation": "DIG-QR|Modern",
        "disambiguation_priority": "70",
        "notes": "Alphanumeric 8-char ID (must contain at least 1 letter) linking to DIG photometric report.",
        "source_name": "TAG_PUBLIC_VERIFY",
        "license": "Clean-Room-Facts",
    },
]

# Explicit repaired rows for known corrupted Part 7 entries.
PART7_REPAIRS: dict[str, dict[str, str]] = {
    "DIAG_BUL_ASE": {
        "genuine_die_markers": "Type 1 (1986-2021): crisp feathers and U-shaped skirt folds; Type 2 (2021-present): anti-counterfeit reeded edge gap on left/right side",
        "common_counterfeit_tells": "Magnetic steel/copper core (26g-29g); thick >3.2mm planchet to compensate for lower density; missing Type 2 edge gap",
        "field_test_action": "Run neodymium slide test, check 40.6mm x 2.98mm calipers, and verify Type 2 edge gap",
    },
    "DIAG_BUL_AGE": {
        "genuine_die_markers": "22k crown gold alloy (91.67% Au, 3% Ag, 5.33% Cu) gives slightly copper-gold hue; crisp Capitol building and fine rays",
        "common_counterfeit_tells": "Gold-plated tungsten core (usually 3.0mm+ thick or dull thud on ping test); wrong weight (<33.8g or >34.1g)",
        "field_test_action": "Verify 33.93g gross weight, 32.7mm x 2.87mm dimensions, and ring frequency",
    },
    "DIAG_BUL_KRUGERRAND_AU": {
        "genuine_die_markers": "22k copper-gold alloy (91.67% Au, 8.33% Cu) with distinctive orange-gold tint; 160 edge reeds (1967-1984) or 180 edge reeds",
        "common_counterfeit_tells": "Yellow 24k color instead of orange-copper 22k hue; wrong reed count; weight outside 33.93g",
        "field_test_action": "Verify orange-gold 22k color, 33.93g weight, and 32.77mm x 2.84mm dimensions",
    },
    "DIAG_BUL_BRITANNIA_AU": {
        "genuine_die_markers": "2021+: latent image hologram (padlock/trident), surface wave animation, micro-text DECUS ET TUTAMEN, and tincture lines on Union shield",
        "common_counterfeit_tells": "Static/non-shifting padlock-trident hologram; missing shield tincture lines; wrong thickness",
        "field_test_action": "Tilt coin under light to verify padlock-to-trident latent image shift",
    },
    "DIAG_BUL_GEIGER_BAR": {
        "genuine_die_markers": "Pearl-finish obverse, textured high-relief reverse, reeded edge, UV-fluorescent LEV logo + serial number on back",
        "common_counterfeit_tells": "Missing UV-reactive LEV security print under 365nm UV light; smooth unreeded edge; wrong weight",
        "field_test_action": "Shine 365nm UV light on reverse to confirm glowing LEV emblem and serial",
    },
}

# Explicit repaired rows for known corrupted Part 9 entries.
PART9_REPAIRS: dict[str, dict[str, str]] = {
    "NOTE-GB-001": {
        "gold_or_silver_backing": "0.0005 ozt (0.01555 g) .9999 Au",
        "ocr_keywords": "GOLDBACK;1/2;HALF;24K GOLD;1/2000 TROY OUNCE",
        "local_guardrails": "1/2 Goldback = 0.0005 ozt fine gold (1/2000 ozt); lock to Goldback benchmark rate",
    },
    "NOTE-SIG-001": {
        "district_seal_or_printer_rules": "A1=Boston, B2=New York, C3=Philadelphia, D4=Cleveland, E5=Richmond, F6=Atlanta, G7=Chicago, H8=St. Louis, I9=Minneapolis, J10=Kansas City, K11=Dallas, L12=San Francisco",
        "gold_or_silver_backing": "Fiat (Legal Tender)",
        "fancy_serial_or_key_rules": "FRB District Letter must match District Seal Number (A=1..L=12)",
        "ocr_keywords": "FEDERAL RESERVE BANK OF;BOSTON;NEW YORK;PHILADELPHIA;CLEVELAND;RICHMOND;ATLANTA;CHICAGO;ST. LOUIS;MINNEAPOLIS;KANSAS CITY;DALLAS;SAN FRANCISCO",
        "local_guardrails": "Deterministic offline rule: Serial District Letter must equal District Seal Number",
    },
    "NOTE-SIG-002": {
        "district_seal_or_printer_rules": "Regex checks: Solid (^(\\d)\\1{7}$), Radar (^(\\d)(\\d)(\\d)(\\d)\\4\\3\\2\\1$), Repeater (^(\\d{4})\\1$), Super Repeater (^(\\d{2})\\1{3}$), Binary (^[01]{8}$), Ladder (12345678|87654321), Low (<00001000), Birthday (MMDDYYYY/YYYYMMDD)",
        "gold_or_silver_backing": "Fiat (Legal Tender)",
        "fancy_serial_or_key_rules": "Apply regex checks against 8-digit numeric serial core",
        "ocr_keywords": "N/A",
        "local_guardrails": "Automatically tag fancy serials locally immediately after RapidOCR extracts the 8-digit serial",
    },
}

# Explicit repaired rows for known corrupted Part 15 collector set definitions.
PART15_REPAIRS: dict[str, dict[str, str]] = {
    "SET-US-1D-SBA-SAC": {
        "series_scope": "Small Golden & CuNi Dollars",
        "years_covered": "1979-present",
        "total_slots": "85",
        "key_slots": "1979-P Wide Rim (Near Date); 1981-P/D/S NIFC; 2000-P Cheerios",
        "completion_rule": "All business/NIFC circulation issues",
        "ocr_auto_assign_rule": "Match series in (SBA_DOLLAR, SAC_DOLLAR) + year + mint_mark",
        "notes": "2012-present Native American dollars are NIFC",
    },
    "SET-US-1D-PRES": {
        "series_scope": "Presidential (2007-2016/2020) & Innovation (2018-present)",
        "years_covered": "2007-present",
        "total_slots": "140",
        "key_slots": "2012-2016 NIFC Presidentials; 2018-present NIFC Innovations",
        "completion_rule": "All P and D issues per design",
        "ocr_auto_assign_rule": "Match series in (PRES_DOLLAR, INNOV_DOLLAR) + design + mint_mark",
        "notes": "Edge-lettered dates and mintmarks",
    },
    "SET-BUL-LIBERTAD": {
        "series_scope": "1 oz .999 Fine Silver Libertads",
        "years_covered": "1982-present",
        "total_slots": "45",
        "key_slots": "1998; 1999; 1997; 1996",
        "completion_rule": "1 bullion 1 oz coin per year (Type 1 1982-1995; Type 2 1996-present)",
        "ocr_auto_assign_rule": "Match bullion_series=LIBERTAD_AG + year",
        "notes": "Ultra-low mintage years (1998 mintage 67,000) drive high premiums",
    },
    "SET-BUL-KANG-KOOK": {
        "series_scope": "1 oz .999/.9999 Silver Annual Design Changes",
        "years_covered": "1990-present",
        "total_slots": "37",
        "key_slots": "1990 Kookaburra; 2007 Koala; 2008 Kookaburra",
        "completion_rule": "1 bullion 1 oz coin per annual reverse design",
        "ocr_auto_assign_rule": "Match bullion_series in (KOOKABURRA, KOALA) + year",
        "notes": "Every year features a unique reverse design",
    },
    "SET-BUL-LUNAR": {
        "set_name": "Perth Mint Lunar Series I, II & III (12-Year Zodiac)",
        "publisher_standard": "Perth Mint",
        "series_scope": "12-Year Chinese Zodiac Bullion Cycles",
        "years_covered": "1996-present",
        "total_slots": "12",
        "key_slots": "Year of the Dragon (2000/2012/2024); Year of the Tiger; Year of the Snake",
        "completion_rule": "All 12 Zodiac animals within a single series cycle (I, II, or III)",
        "ocr_auto_assign_rule": "Match bullion_series=PERTH_LUNAR + series_num + animal",
        "notes": "Collectors complete 12-coin wooden presentation boxes per cycle",
    },
    "SET-BUL-QB-TUDOR": {
        "series_scope": "2 oz Silver / 1/4 oz Gold / 1 oz Gold Heraldic Series",
        "years_covered": "2016-present",
        "total_slots": "10",
        "key_slots": "Queen's Beasts Completer Coin; Lion of England; Griffin of Edward III",
        "completion_rule": "All 10 heraldic beasts in a matching metal/weight tier",
        "ocr_auto_assign_rule": "Match bullion_series in (QUEENS_BEASTS, TUDOR_BEASTS) + beast_code",
        "notes": "Completer coin sits in center of 10-coin display",
    },
    "SET-BUL-GEIGER-SQ": {
        "series_scope": "1g, 5g, 10g, 20g, 1 oz, 50g, 100g, 250g, 500g, 1kg",
        "years_covered": "2017-present",
        "total_slots": "10",
        "key_slots": "1g in Assay; 100g Square; 1kg Square",
        "completion_rule": "1 square bar of each standard weight tier in matching metal",
        "ocr_auto_assign_rule": "Match refiner=GEIGER + shape=SQUARE + weight_g",
        "notes": "Popular weight-ladder stacking set",
    },
    "SET-BUL-VALCAMBI": {
        "series_scope": "50x1g, 100x1g, 20x1g, 10x1/10oz in Gold, Silver, Platinum, Palladium",
        "years_covered": "2011-present",
        "total_slots": "4",
        "key_slots": "100x1g Silver CombiBar; 50x1g Gold CombiBar; 50x1g Palladium",
        "completion_rule": "1 intact sealed assay CombiBar per metal type",
        "ocr_auto_assign_rule": "Match refiner=VALCAMBI + product=COMBIBAR + metal",
        "notes": "Tracked as intact sheet or individual 1g broken bars",
    },
    "SET-CUR-SIL-CERT": {
        "series_scope": "1928-1957 $1, $5, $10 Blue Seal + WWII Hawaii & North Africa Notes",
        "years_covered": "1928-1957",
        "total_slots": "10",
        "key_slots": "1928E $1 (Vinson/Julian); 1935A Hawaii $1; 1935A North Africa $1/$5/$10; 1934 $10 Yellow Seal",
        "completion_rule": "1 representative note per major seal color and denomination subtype",
        "ocr_auto_assign_rule": "Match currency_type=US_SILVER_CERT + series + seal_color",
        "notes": "Includes Blue, Brown (Hawaii), and Yellow (North Africa) seals",
    },
    "SET-CUR-USN-RED": {
        "series_scope": "1928-1966 $2, $5, and $100 Red Seal Notes",
        "years_covered": "1928-1966",
        "total_slots": "6",
        "key_slots": "1928B $2 Red Seal; 1966 $100 Red Seal",
        "completion_rule": "1 note of each major small-size Red Seal subtype",
        "ocr_auto_assign_rule": "Match currency_type=US_LEGAL_TENDER + seal_color=RED",
        "notes": "Red treasury seal and serial numbers",
    },
    "SET-CUR-GB-STATE": {
        "series_scope": "Utah, Nevada, New Hampshire, Wyoming, South Dakota, Florida, Oklahoma (1/2 to 100)",
        "years_covered": "2019-present",
        "total_slots": "45",
        "key_slots": "2019 Utah First Year Release; 50 & 100 Goldback notes; Limited Early Release editions",
        "completion_rule": "All denominations (1/4, 1/2, 1, 2, 5, 10, 25, 50, 100) per state series",
        "ocr_auto_assign_rule": "Match asset_class=GOLDBACK + state + denom",
        "notes": "Early states lack 1/2 and 2 denominations; Florida/Oklahoma introduced expanded tiers",
    },
    "SET-CUR-EURO-CC": {
        "series_scope": "All 20+ Eurozone Member States & Microstates",
        "years_covered": "2004-present",
        "total_slots": "24",
        "key_slots": "Monaco Grace Kelly (2007); Vatican City; San Marino; Andorra",
        "completion_rule": "1 EUR 2 commemorative coin from each Euro-issuing country/microstate",
        "ocr_auto_assign_rule": "Match series=EURO_2E_CC + country_code",
        "notes": "Microstates (MC, VA, SM, AD) are key collector targets",
    },
    "SET-WLD-CAN-1967": {
        "series_scope": "1c Dove, 5c Rabbit, 10c Mackerel, 25c Lynx, 50c Wolf, $1 Goose",
        "years_covered": "1967",
        "total_slots": "6",
        "key_slots": "1967 10c & 25c (50% vs 80% silver); 1967 $20 Gold Commemorative",
        "completion_rule": "All 6 circulating wildlife denominations from 1967",
        "ocr_auto_assign_rule": "Match country=CA + year=1967 + denom",
        "notes": "Designed by Alex Colville; 10c/25c split between .800 and .500 silver",
    },
    "SET-TCG-PKM-BASE": {
        "series_scope": "16 Holos, 16 Rares, 32 Uncommons, 38 Commons/Trainers/Energy",
        "years_covered": "1999",
        "total_slots": "102",
        "key_slots": "4/102 Charizard; 2/102 Blastoise; 15/102 Venusaur; 1st Ed Shadowless variants",
        "completion_rule": "All 102 numbered cards in matching edition (1st Ed, Shadowless, or Unlimited)",
        "ocr_auto_assign_rule": "Match tcg=POKEMON + set_code=BASE1 + card_num (1..102)",
        "notes": "Shadowless lacks drop shadow right of artwork box",
    },
    "SET-TCG-MTG-P9": {
        "series_scope": "Alpha / Beta / Unlimited Iconic Restricted Cards",
        "years_covered": "1993",
        "total_slots": "9",
        "key_slots": "Black Lotus; Ancestral Recall; Time Walk; Mox Sapphire/Jet/Pearl/Ruby/Emerald; Timetwister",
        "completion_rule": "All 9 Power Nine cards from LEA, LEB, or 2ED",
        "ocr_auto_assign_rule": "Match tcg=MTG + set_code in (LEA, LEB, 2ED) + card_name",
        "notes": "Ultimate vintage TCG benchmark set",
    },
}


def _col_to_idx(col_ref: str) -> int:
    letters = re.sub(r"[^A-Z]", "", col_ref)
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def _read_xlsx_rows(path: Path) -> list[list[str]]:
    with zipfile.ZipFile(path) as z:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            sroot = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in sroot.findall("main:si", XLSX_NS):
                shared.append(
                    "".join(
                        t.text or ""
                        for t in si.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")
                    )
                )
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        rid_map = {
            r.attrib["Id"]: r.attrib["Target"]
            for r in rels.findall("pkgrel:Relationship", XLSX_NS)
        }
        sheet = wb.findall(".//main:sheet", XLSX_NS)[0]
        rid = sheet.attrib[
            "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
        ]
        target = rid_map[rid]
        if not target.startswith("xl/"):
            target = "xl/" + target.lstrip("/")
        sroot = ET.fromstring(z.read(target))
        rows: list[list[str]] = []
        for row in sroot.findall(".//main:sheetData/main:row", XLSX_NS):
            cells: dict[int, str] = {}
            for c in row.findall("main:c", XLSX_NS):
                ref = c.attrib.get("r", "")
                idx = _col_to_idx(ref) if ref else len(cells)
                t = c.attrib.get("t")
                v = c.find("main:v", XLSX_NS)
                if t == "s" and v is not None:
                    val = shared[int(v.text or "0")]
                elif t == "inlineStr":
                    val = "".join(
                        x.text or ""
                        for x in c.iter(
                            "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"
                        )
                    )
                elif v is not None:
                    val = v.text or ""
                else:
                    val = ""
                cells[idx] = val.strip() if isinstance(val, str) else str(val)
            if cells:
                arr = [cells.get(i, "") for i in range(max(cells) + 1)]
                if any(x.strip() for x in arr):
                    rows.append(arr)
        return rows


def _excel_serial_to_fraction(val: str) -> str:
    s = str(val or "").strip()
    if re.fullmatch(r"4[56]\d{3}(?:\.0+)?", s):
        days = int(float(s))
        d = EXCEL_EPOCH + dt.timedelta(days=days)
        return f"{d.month}/{d.day}"
    return s


def _clean_float_int(val: str) -> str:
    s = str(val or "").strip()
    if re.fullmatch(r"\d+\.0+", s):
        return s.split(".")[0]
    return s


def _normalize_decimal_str(val: str) -> str:
    s = str(val or "").strip()
    if re.fullmatch(r"-?\d+(?:\.\d+)?[eE][+-]?\d+", s):
        try:
            d = Decimal(s)
            return format(d, "f").rstrip("0").rstrip(".") or "0"
        except InvalidOperation:
            return s
    return s


def _rejoin_unbalanced_delimiters(cells: list[str]) -> list[str]:
    out: list[str] = []
    i = 0
    while i < len(cells):
        cur = cells[i]
        brace_bal = cur.count("{") - cur.count("}")
        paren_bal = cur.count("(") - cur.count(")")
        while (brace_bal > 0 or paren_bal > 0) and i + 1 < len(cells):
            i += 1
            cur = f"{cur},{cells[i]}"
            brace_bal = cur.count("{") - cur.count("}")
            paren_bal = cur.count("(") - cur.count(")")
        out.append(cur)
        i += 1
    return out


_PART9_BACKING_RE = re.compile(
    r"(?:fiat|legal tender|silver|gold|24k|backed|\bozt\b|varies by type|demonetized)",
    re.I,
)


def _repair_part9_row(cells: list[str], ncols: int) -> list[str]:
    if len(cells) == ncols:
        return cells
    if len(cells) < ncols:
        return cells + [""] * (ncols - len(cells))
    prefix = cells[:8]
    tail = cells[8:]
    ocr_idx = None
    for idx in range(len(tail) - 1, -1, -1):
        val = tail[idx]
        if ";" in val and val == val.upper() and any(ch.isalpha() for ch in val):
            ocr_idx = idx
            break
    if ocr_idx is None:
        for idx in range(len(tail) - 2, -1, -1):
            if ";" in tail[idx]:
                ocr_idx = idx
                break
    if ocr_idx is None:
        ocr_idx = len(tail) - 2
    ocr_keywords = tail[ocr_idx]
    local_guardrails = ", ".join(x for x in tail[ocr_idx + 1 :] if x != "")
    middle = tail[:ocr_idx]
    backing_idx = None
    for idx, val in enumerate(middle):
        if _PART9_BACKING_RE.search(val) and len(val) <= 64 and idx >= 1:
            if any(
                k in val.lower()
                for k in ("ozt", "fiat", "varies by type", "legal tender", "historical gold", "backed", "demonetized")
            ):
                backing_idx = idx
                break
    if backing_idx is None:
        backing_idx = 1 if len(middle) >= 2 else 0
    district_rules = ", ".join(x for x in middle[:backing_idx] if x != "")
    backing = middle[backing_idx] if backing_idx < len(middle) else ""
    fancy_rules = ", ".join(x for x in middle[backing_idx + 1 :] if x != "")
    return prefix + [district_rules, backing, fancy_rules, ocr_keywords, local_guardrails]


def _repair_generic_row(key: str, raw_cells: list[str], ncols: int) -> list[str]:
    cells = _rejoin_unbalanced_delimiters(list(raw_cells))
    if key == "part9":
        repaired = _repair_part9_row(cells, ncols)
    elif len(cells) > ncols:
        repaired = cells[: ncols - 1] + [", ".join(cells[ncols - 1 :])]
    elif len(cells) < ncols:
        repaired = cells + [""] * (ncols - len(cells))
    else:
        repaired = cells

    if key == "part14" and len(repaired) > 6:
        repaired[6] = _excel_serial_to_fraction(repaired[6])
    if key == "part6":
        repaired = [
            re.sub(
                r"\b(4[56]\d{3}\.0+)\b",
                lambda m: _excel_serial_to_fraction(m.group(1)),
                cell,
            )
            for cell in repaired
        ]
    return repaired


def _load_workbooks() -> dict[str, list[dict[str, str]]]:
    files = sorted(INPUTS_DIR.glob("*.xlsx"))
    if len(files) < 15:
        raise SystemExit(f"Expected 15 xlsx files in {INPUTS_DIR}, found {len(files)}")
    parsed: dict[str, list[dict[str, str]]] = {}
    for path in files:
        matched_key = None
        for frag, key in WORKBOOK_MATCHERS:
            if frag in path.name:
                matched_key = key
                break
        if matched_key is None:
            raise ValueError(f"Unrecognized workbook: {path.name}")
        rows = _read_xlsx_rows(path)
        headers = [h.strip() for h in rows[0]]
        ncols = len(headers)
        out: list[dict[str, str]] = []
        for raw in rows[1:]:
            repaired = _repair_generic_row(matched_key, raw, ncols)
            rec = {headers[i]: repaired[i] for i in range(ncols)}
            out.append(rec)
        parsed[matched_key] = out
    return parsed


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            writer.writerow(
                {k: "" if r.get(k) is None else _normalize_decimal_str(str(r.get(k))) for k in fieldnames}
            )


def _slug(val: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(val or "").lower()).strip("_") or "item"


def _load_curated_spotter_varieties() -> list[dict[str, Any]]:
    spot_path = PACKS_DIR / "numismatics" / "us_spotter_guide.json"
    if not spot_path.exists():
        return []
    rows = json.loads(spot_path.read_text(encoding="utf-8"))
    out: list[dict[str, Any]] = []
    for r in rows:
        if r.get("item_kind") != "VARIETY":
            continue
        rk = str(r.get("ref_key") or "")
        if not rk.startswith("us_spot_"):
            continue
        extra = dict(r.get("extra_specs") or {})
        cat = dict(r.get("catalog_numbers") or {})
        out.append(
            {
                "variety_id": rk,
                "parent_ref_key": str(extra.get("parent_ref_key") or ""),
                "series_name": str(r.get("series") or ""),
                "year": _clean_float_int(str(r.get("year_start") or "")),
                "mint_mark": (r.get("valid_mint_marks") or [""])[0] if isinstance(r.get("valid_mint_marks"), list) else "",
                "fs_number": str(cat.get("FS") or ""),
                "vam_number": str(cat.get("VAM") or ""),
                "overton_number": str(cat.get("OVERTON") or ""),
                "sheldon_number": str(cat.get("SHELDON") or ""),
                "coneca_number": str(cat.get("CONECA") or ""),
                "variety_title": str(r.get("title") or ""),
                "error_classification": str(extra.get("error_type") or ""),
                "rarity_tier": str(extra.get("rarity_tier") or extra.get("key_tier") or ""),
                "diagnostic_text": " ".join(str(x) for x in (extra.get("diagnostics") or []) if x),
                "pmd_check": str(extra.get("pmd_check") or ""),
                "source_name": "STACKER_STASH_CLEAN_ROOM",
                "license": "Clean-Room-Facts",
            }
        )
    return out


def _clean_extended_row57(row: dict[str, str]) -> dict[str, str]:
    """Repair Extended Row 57 (DEALER_OPS) missing 1 column."""
    if row.get("item_code") != "BUY-DESK-HOLD-RULES" and row.get("category_code") != "DLR-HOLD":
        return row
    fixed = dict(row)
    fixed["edge_or_finish"] = "Compliance-Ledger"
    fixed["attribute_code_1"] = "Police-Hold-Timer"
    fixed["attribute_code_2"] = "IRS-1099B-Rules"
    fixed["diagnostic_or_rule_text"] = (
        "Configurable municipal hold periods (typically 7-30 days) for non-bullion/scrap/numismatic purchases; "
        "photo ID capture; IRS Form 1099-B reporting threshold flags for qualifying dealer sales."
    )
    return fixed


def main() -> int:
    wb = _load_workbooks()
    CORPUS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. metallurgy_specs.csv (Master metallurgy_spec)
    met_rows: list[dict[str, str]] = []
    for r in wb["master"]:
        if r.get("table_type") != "metallurgy_spec":
            continue
        spec_id = r.get("record_id") or _slug(r.get("series_or_issuer", ""))
        fineness = _normalize_decimal_str(r.get("purity_fineness", "0"))
        comp = r.get("metal_composition", "")
        u_comp = comp.upper()
        if "GOLD" in u_comp or "AU" in u_comp:
            metal_type = "GOLD"
        elif "SILVER" in u_comp or "AG" in u_comp:
            metal_type = "SILVER"
        elif "PLATINUM" in u_comp or "PT" in u_comp:
            metal_type = "PLATINUM"
        elif "PALLADIUM" in u_comp or "PD" in u_comp:
            metal_type = "PALLADIUM"
        elif "COPPER" in u_comp or "BRONZE" in u_comp:
            metal_type = "COPPER"
        elif "STEEL" in u_comp:
            metal_type = "STEEL"
        elif "ZINC" in u_comp:
            metal_type = "ZINC"
        elif "NICKEL" in u_comp:
            metal_type = "NICKEL"
        else:
            metal_type = "NONE"
        met_rows.append(
            {
                "spec_id": spec_id,
                "series_id": _slug(r.get("series_or_issuer", "")),
                "asset_class": r.get("asset_class", ""),
                "series_or_issuer": r.get("series_or_issuer", ""),
                "denomination": r.get("denomination_or_size", ""),
                "year_start": _clean_float_int(r.get("year_start", "")),
                "year_end": _clean_float_int(r.get("year_end", "")),
                "mint_or_prefix": r.get("mint_or_prefix", ""),
                "weight_g": _normalize_decimal_str(r.get("weight_g", "0")),
                "tolerance_g": _normalize_decimal_str(r.get("tolerance_g", "0")),
                "diameter_mm": _normalize_decimal_str(r.get("diameter_mm", "0")),
                "thickness_mm": _normalize_decimal_str(r.get("thickness_mm", "0")),
                "edge_type": r.get("edge_type", ""),
                "alloy_breakdown": comp,
                "metal_type": metal_type,
                "fineness": fineness,
                "source_asw_agw_ozt": _normalize_decimal_str(r.get("asw_agw_ozt", "0")),
                "diagnostic_prompt": r.get("diagnostic_prompt_or_rule", ""),
                "rarity_or_tier": r.get("rarity_or_tier", ""),
                "source_name": "US_MINT_PD",
                "license": "Public-Domain",
            }
        )
    _write_csv(
        CORPUS_DIR / "metallurgy_specs.csv",
        [
            "spec_id", "series_id", "asset_class", "series_or_issuer", "denomination",
            "year_start", "year_end", "mint_or_prefix", "weight_g", "tolerance_g",
            "diameter_mm", "thickness_mm", "edge_type", "alloy_breakdown", "metal_type",
            "fineness", "source_asw_agw_ozt", "diagnostic_prompt", "rarity_or_tier",
            "source_name", "license",
        ],
        met_rows,
    )

    # 2. coin_master_catalog.csv (Part 3 Key Dates & Mintage/Survival)
    kd_fields = [
        "ref_key", "record_type", "series_code", "series_name", "year", "mint_mark",
        "key_date_tier", "original_mintage", "survival_estimate_total", "survival_estimate_ms",
        "key_diagnostic_or_note", "spec_id", "source_name", "license",
    ]
    kd_rows: list[dict[str, str]] = []
    seen_kd: set[str] = set()
    for i, r in enumerate(wb["part3"], start=1):
        series = r.get("series_name", "")
        scode = r.get("series_code", "")
        year = _clean_float_int(r.get("year", ""))
        mint = r.get("mint_mark", "")
        base_id = f"kd_{_slug(scode or series)}_{year}_{_slug(mint or 'p')}"
        raw_id = base_id if base_id not in seen_kd else f"{base_id}_{i}"
        seen_kd.add(raw_id)
        kd_rows.append(
            {
                "ref_key": raw_id,
                "record_type": r.get("record_type", "COIN_MINTAGE"),
                "series_code": scode,
                "series_name": series,
                "year": year,
                "mint_mark": mint,
                "key_date_tier": r.get("rarity_tier", ""),
                "original_mintage": _clean_float_int(r.get("original_mintage", "")),
                "survival_estimate_total": _clean_float_int(r.get("survival_estimate_total", "")),
                "survival_estimate_ms": _clean_float_int(r.get("survival_estimate_ms", "")),
                "key_diagnostic_or_note": r.get("key_diagnostic_or_note", ""),
                "spec_id": "",
                "source_name": "STACKER_STASH_CLEAN_ROOM",
                "license": "Clean-Room-Facts",
            }
        )
    _write_csv(CORPUS_DIR / "coin_master_catalog.csv", kd_fields, kd_rows)

    # 3. varieties_and_errors.csv (Part 4 + Master variety_error + all 36 us_spot_ rows; NO USD prices!)
    var_fields = [
        "variety_id", "parent_ref_key", "record_type", "series_name", "year", "mint_mark",
        "fs_number", "vam_number", "overton_number", "sheldon_number", "coneca_number",
        "catalog_code", "variety_title", "error_classification", "rarity_tier",
        "diagnostic_checkpoint", "distinguishing_markers", "diagnostic_text",
        "pmd_check", "source_name", "license",
    ]
    var_rows: list[dict[str, str]] = []
    seen_var: set[str] = set()
    for i, r in enumerate(wb["part4"], start=1):
        cat_code = r.get("Catalog_Code", "").strip()
        series = r.get("Series_Name", "")
        year = _clean_float_int(r.get("Year", ""))
        mint = r.get("Mint_Mark", "")
        base_id = f"var_{_slug(cat_code or series)}_{year}_{_slug(mint or 'p')}"
        vid = base_id if base_id not in seen_var else f"{base_id}_{i}"
        seen_var.add(vid)
        fs_num = cat_code if cat_code.upper().startswith("FS") else ""
        vam_num = cat_code if cat_code.upper().startswith("VAM") else ""
        ov_num = cat_code if re.match(r"^O-\d+", cat_code, re.I) else ""
        sh_num = cat_code if re.match(r"^S-\d+", cat_code, re.I) else ""
        cp = r.get("Diagnostic_Checkpoint", "").strip()
        dm = r.get("Distinguishing_Markers", "").strip()
        diag = " ".join(x for x in (cp, dm) if x).strip()
        # Explicitly exclude Estimated_Raw_Value_Range_USD.
        var_rows.append(
            {
                "variety_id": vid,
                "parent_ref_key": "",
                "record_type": r.get("Record_Type", ""),
                "series_name": series,
                "year": year,
                "mint_mark": mint,
                "fs_number": fs_num,
                "vam_number": vam_num,
                "overton_number": ov_num,
                "sheldon_number": sh_num,
                "coneca_number": "",
                "catalog_code": cat_code,
                "variety_title": r.get("Variety_or_Error_Title", ""),
                "error_classification": r.get("Record_Type", ""),
                "rarity_tier": r.get("Rarity_Tier", ""),
                "diagnostic_checkpoint": cp,
                "distinguishing_markers": dm,
                "diagnostic_text": diag,
                "pmd_check": r.get("False_Alarm_PMD_Check", ""),
                "source_name": "STACKER_STASH_CLEAN_ROOM",
                "license": "Clean-Room-Facts",
            }
        )
    for r in wb["master"]:
        if r.get("table_type") != "variety_error":
            continue
        vid = r.get("record_id") or f"var_m_{len(var_rows)+1}"
        if vid in seen_var:
            continue
        seen_var.add(vid)
        attr = r.get("attribution_code", "").strip()
        var_rows.append(
            {
                "variety_id": vid,
                "parent_ref_key": "",
                "record_type": "MASTER_VARIETY",
                "series_name": r.get("series_or_issuer", ""),
                "year": _clean_float_int(r.get("year_start", "")),
                "mint_mark": r.get("mint_or_prefix", ""),
                "fs_number": attr if attr.upper().startswith("FS") else "",
                "vam_number": attr if attr.upper().startswith("VAM") else "",
                "overton_number": attr if re.match(r"^O-\d+", attr, re.I) else "",
                "sheldon_number": attr if re.match(r"^S-\d+", attr, re.I) else "",
                "coneca_number": "",
                "catalog_code": attr,
                "variety_title": r.get("variety_or_rule_title", ""),
                "error_classification": r.get("asset_class", ""),
                "rarity_tier": r.get("rarity_or_tier", ""),
                "diagnostic_checkpoint": r.get("diagnostic_prompt_or_rule", ""),
                "distinguishing_markers": "",
                "diagnostic_text": r.get("diagnostic_prompt_or_rule", ""),
                "pmd_check": "",
                "source_name": "STACKER_STASH_CLEAN_ROOM",
                "license": "Clean-Room-Facts",
            }
        )
    for sr in _load_curated_spotter_varieties():
        if sr["variety_id"] in seen_var:
            continue
        seen_var.add(sr["variety_id"])
        cat_code = sr.get("fs_number") or sr.get("vam_number") or sr.get("overton_number") or sr.get("sheldon_number") or ""
        sr["record_type"] = "SPOTTER_VARIETY"
        sr["catalog_code"] = cat_code
        sr["diagnostic_checkpoint"] = sr["diagnostic_text"]
        sr["distinguishing_markers"] = ""
        var_rows.append(sr)
    _write_csv(CORPUS_DIR / "varieties_and_errors.csv", var_fields, var_rows)

    # 4. slab_and_barcode_rules.csv (complete 13 graders)
    _write_csv(
        CORPUS_DIR / "slab_and_barcode_rules.csv",
        [
            "service_code", "asset_class", "cert_regex", "barcode_format",
            "url_regex", "verify_url_template", "label_generation",
            "disambiguation_priority", "notes", "source_name", "license",
        ],
        SLAB_AND_BARCODE_RULES,
    )

    # 5. pmd_rules.csv (clean Master pmd_filter rows only; no stray None row)
    pmd_rows = [
        {
            "rule_id": r.get("record_id", ""),
            "pmd_code": r.get("attribution_code", ""),
            "title": r.get("variety_or_rule_title", ""),
            "diagnostic_rule": r.get("diagnostic_prompt_or_rule", ""),
            "edge_clue": r.get("edge_type", ""),
            "tier": r.get("rarity_or_tier", ""),
            "source_name": "STACKER_STASH_CLEAN_ROOM",
            "license": "Clean-Room-Facts",
        }
        for r in wb["master"]
        if r.get("table_type") == "pmd_filter" and r.get("record_id")
    ]
    _write_csv(
        CORPUS_DIR / "pmd_rules.csv",
        ["rule_id", "pmd_code", "title", "diagnostic_rule", "edge_clue", "tier", "source_name", "license"],
        pmd_rows,
    )

    # 6. us_series_master.csv (Part 5 + Master bullion/coin? Keep Part 5 + Extended US)
    us_hdr = [k for k in wb["part5"][0].keys()] + ["source_name", "license"]
    us_rows = []
    for r in wb["part5"]:
        rec = dict(r)
        for yr_k in ("year_start", "year_end"):
            if yr_k in rec:
                rec[yr_k] = _clean_float_int(rec[yr_k])
        rec["source_name"] = "US_MINT_PD"
        rec["license"] = "Public-Domain"
        us_rows.append(rec)
    _write_csv(CORPUS_DIR / "us_series_master.csv", us_hdr, us_rows)

    # 7. modern_bullion.csv (Part 6)
    mb_hdr = [k for k in wb["part6"][0].keys()] + ["source_name", "license"]
    mb_rows = []
    for r in wb["part6"]:
        rec = dict(r)
        for yr_k in ("year_start", "year_end"):
            if yr_k in rec:
                rec[yr_k] = _clean_float_int(rec[yr_k])
        rec["source_name"] = "US_MINT_PD"
        rec["license"] = "Public-Domain"
        mb_rows.append(rec)
    _write_csv(CORPUS_DIR / "modern_bullion.csv", mb_hdr, mb_rows)

    # 8. counterfeit_diagnostics.csv (Part 7 with repaired shifted rows)
    cf_hdr = [k for k in wb["part7"][0].keys()] + ["source_name", "license"]
    cf_rows = []
    for r in wb["part7"]:
        rec = dict(r)
        did = rec.get("diagnostic_id", "")
        if did in PART7_REPAIRS:
            rec.update(PART7_REPAIRS[did])
        rec["source_name"] = "STACKER_STASH_CLEAN_ROOM"
        rec["license"] = "Clean-Room-Facts"
        cf_rows.append(rec)
    _write_csv(CORPUS_DIR / "counterfeit_diagnostics.csv", cf_hdr, cf_rows)

    # 9. world_ancient_taxonomy.csv (Part 8 with PROPER ocr_keywords_legends & local_id_and_attribution_rules mapping + Extended world/ancient)
    wa_fields = [
        "corpus_id", "asset_class", "region_era", "issuing_authority",
        "denomination_or_type", "date_range", "mintmarks_or_mints", "metal_alloy",
        "fineness", "weight_g", "diameter_mm", "asw_agw_ozt",
        "ocr_keywords", "diagnostics", "source_name", "license",
    ]
    wa_rows: list[dict[str, str]] = []
    for r in wb["part8"]:
        wa_rows.append(
            {
                "corpus_id": r.get("corpus_id", ""),
                "asset_class": r.get("asset_class", ""),
                "region_era": r.get("region_era", ""),
                "issuing_authority": r.get("issuing_authority", ""),
                "denomination_or_type": r.get("denomination_or_type", ""),
                "date_range": r.get("date_range", ""),
                "mintmarks_or_mints": r.get("mintmarks_or_mints", ""),
                "metal_alloy": r.get("metal_alloy", ""),
                "fineness": r.get("fineness", ""),
                "weight_g": r.get("weight_g", ""),
                "diameter_mm": r.get("diameter_mm", ""),
                "asw_agw_ozt": r.get("asw_agw_ozt", ""),
                "ocr_keywords": r.get("ocr_keywords_legends", ""),
                "diagnostics": r.get("local_id_and_attribution_rules", ""),
                "source_name": "ANS_NOMISMA_CC_BY_SA",
                "license": "CC-BY-SA-4.0",
            }
        )
    for r in wb["extended"]:
        if r.get("record_type", "").upper() in {"WORLD_COIN", "ANCIENT_COIN", "ANCIENT", "WORLD COIN"} or r.get("asset_class", "").upper() in {"WORLD_COIN", "ANCIENT_COIN", "ANCIENT", "WORLD COIN"}:
            wa_rows.append(
                {
                    "corpus_id": r.get("item_code", ""),
                    "asset_class": r.get("asset_class", ""),
                    "region_era": r.get("country_or_issuer", ""),
                    "issuing_authority": r.get("country_or_issuer", ""),
                    "denomination_or_type": r.get("item_name", ""),
                    "date_range": f"{_clean_float_int(r.get('year_start',''))}-{_clean_float_int(r.get('year_end',''))}".strip("-"),
                    "mintmarks_or_mints": "",
                    "metal_alloy": r.get("metal_or_medium", ""),
                    "fineness": _normalize_decimal_str(r.get("purity_or_spec", "")),
                    "weight_g": _normalize_decimal_str(r.get("gross_weight_g", "")),
                    "diameter_mm": r.get("diameter_or_dim_mm", ""),
                    "asw_agw_ozt": _normalize_decimal_str(r.get("fine_weight_ozt", "")),
                    "ocr_keywords": r.get("attribute_code_1", ""),
                    "diagnostics": r.get("diagnostic_or_rule_text", ""),
                    "source_name": "STACKER_STASH_CLEAN_ROOM",
                    "license": "Clean-Room-Facts",
                }
            )
    _write_csv(CORPUS_DIR / "world_ancient_taxonomy.csv", wa_fields, wa_rows)

    # 10. banknote_rules.csv (Part 9 repaired + Master currency_rule)
    bn_hdr = [k for k in wb["part9"][0].keys()] + ["source_name", "license"]
    bn_rows: list[dict[str, str]] = []
    for r in wb["part9"]:
        rec = dict(r)
        rid = rec.get("record_id", "")
        if rid in PART9_REPAIRS:
            rec.update(PART9_REPAIRS[rid])
        rec["source_name"] = "BEP_PD"
        rec["license"] = "Public-Domain"
        bn_rows.append(rec)
    for r in wb["master"]:
        if r.get("table_type") != "currency_rule":
            continue
        bn_rows.append(
            {
                bn_hdr[0]: r.get("record_id", ""),
                bn_hdr[1]: r.get("asset_class", ""),
                bn_hdr[2]: r.get("series_or_issuer", ""),
                bn_hdr[3]: r.get("variety_or_rule_title", ""),
                bn_hdr[4]: r.get("denomination_or_size", ""),
                bn_hdr[5]: f"{_clean_float_int(r.get('year_start',''))}-{_clean_float_int(r.get('year_end',''))}".strip("-"),
                bn_hdr[6]: "",
                bn_hdr[7]: r.get("mint_or_prefix", ""),
                bn_hdr[8]: "",
                bn_hdr[9]: r.get("metal_composition", ""),
                bn_hdr[10]: r.get("attribution_code", ""),
                bn_hdr[11]: "",
                bn_hdr[12]: r.get("diagnostic_prompt_or_rule", ""),
                "source_name": "BEP_PD",
                "license": "Public-Domain",
            }
        )
    _write_csv(CORPUS_DIR / "banknote_rules.csv", bn_hdr, bn_rows)

    # 11. cards_ocr.csv (Part 10 + Extended card rows)
    c_hdr = [k for k in wb["part10"][0].keys()] + ["source_name", "license"]
    c_rows: list[dict[str, str]] = []
    for r in wb["part10"]:
        rec = dict(r)
        rec["source_name"] = "OPEN_TCG_SCHEMAS"
        rec["license"] = "Clean-Room-Facts"
        c_rows.append(rec)
    for r in wb["extended"]:
        rt = r.get("record_type", "").upper()
        if rt in {"TRADING_CARD", "CARD_SLAB"}:
            c_rows.append(
                {
                    c_hdr[0]: r.get("item_code", ""),
                    c_hdr[1]: rt,
                    c_hdr[2]: r.get("country_or_issuer", ""),
                    c_hdr[3]: r.get("item_name", ""),
                    c_hdr[4]: r.get("attribute_code_1", ""),
                    c_hdr[5]: r.get("attribute_code_2", ""),
                    c_hdr[-3]: r.get("diagnostic_or_rule_text", ""),
                    "source_name": "OPEN_TCG_SCHEMAS",
                    "license": "Clean-Room-Facts",
                }
            )
    _write_csv(CORPUS_DIR / "cards_ocr.csv", c_hdr, c_rows)

    # 12. bullion_refiners.csv (Parts 11 + 12 + Master bullion_asset)
    ref_fields = [
        "refiner_id", "category", "refiner_name", "country", "accreditation",
        "product_type", "metal", "weight_value", "weight_unit", "troy_oz_exact",
        "purity", "dimensions_mm", "assay_packaging", "security_features",
        "ocr_keywords", "notes", "source_name", "license",
    ]
    ref_rows: list[dict[str, str]] = []
    seen_ref: set[str] = set()
    for i, r in enumerate(wb["part11"], start=1):
        rid = r.get("refiner_id") or f"ref_p11_{i}"
        if rid in seen_ref:
            rid = f"{rid}_{i}"
        seen_ref.add(rid)
        ref_rows.append(
            {
                "refiner_id": rid,
                "category": r.get("shape_type", "Major Refiner"),
                "refiner_name": r.get("brand_name", ""),
                "country": r.get("country", ""),
                "accreditation": r.get("accreditation", ""),
                "product_type": r.get("product_line", ""),
                "metal": r.get("metal", ""),
                "weight_value": _normalize_decimal_str(r.get("weight_value", "")),
                "weight_unit": r.get("weight_unit", ""),
                "troy_oz_exact": _normalize_decimal_str(r.get("troy_oz_exact", "")),
                "purity": _normalize_decimal_str(r.get("fineness", "")),
                "dimensions_mm": r.get("dimensions_mm", ""),
                "assay_packaging": r.get("assay_packaging", ""),
                "security_features": r.get("security_features", ""),
                "ocr_keywords": r.get("ocr_keywords", ""),
                "notes": r.get("notes_and_premium_tier", ""),
                "source_name": "LBMA_GD",
                "license": "Clean-Room-Facts",
            }
        )
    for i, r in enumerate(wb["part12"], start=1):
        rid = r.get("entity_id") or f"ref_p12_{i}"
        if rid in seen_ref:
            rid = f"{rid}_{i}"
        seen_ref.add(rid)
        ref_rows.append(
            {
                "refiner_id": rid,
                "category": r.get("category", "BOUTIQUE_POURED"),
                "refiner_name": r.get("mint_or_refiner", ""),
                "country": r.get("country", ""),
                "accreditation": r.get("category", "BOUTIQUE"),
                "product_type": r.get("product_line", ""),
                "metal": r.get("metal", ""),
                "weight_value": r.get("standard_weights_g_or_ozt", ""),
                "weight_unit": "",
                "troy_oz_exact": "",
                "purity": _normalize_decimal_str(r.get("fineness", "")),
                "dimensions_mm": r.get("bar_dimensions_mm", ""),
                "assay_packaging": r.get("assay_card_dimensions_mm", ""),
                "security_features": r.get("security_features", ""),
                "ocr_keywords": r.get("ocr_keywords", ""),
                "notes": r.get("valuation_and_ui_notes", ""),
                "source_name": "STACKER_STASH_CLEAN_ROOM",
                "license": "Clean-Room-Facts",
            }
        )
    for r in wb["master"]:
        if r.get("table_type") != "bullion_asset":
            continue
        rid = r.get("record_id", "")
        if not rid or rid in seen_ref:
            continue
        seen_ref.add(rid)
        ref_rows.append(
            {
                "refiner_id": rid,
                "category": r.get("asset_class", "BULLION"),
                "refiner_name": r.get("series_or_issuer", ""),
                "country": "",
                "accreditation": "",
                "product_type": r.get("variety_or_rule_title", ""),
                "metal": r.get("metal_composition", ""),
                "weight_value": _normalize_decimal_str(r.get("weight_g", "")),
                "weight_unit": "g",
                "troy_oz_exact": _normalize_decimal_str(r.get("asw_agw_ozt", "")),
                "purity": _normalize_decimal_str(r.get("purity_fineness", "")),
                "dimensions_mm": f"{r.get('diameter_mm','')} x {r.get('thickness_mm','')}".strip(" x"),
                "assay_packaging": "",
                "security_features": r.get("diagnostic_prompt_or_rule", ""),
                "ocr_keywords": r.get("attribution_code", ""),
                "notes": r.get("rarity_or_tier", ""),
                "source_name": "STACKER_STASH_CLEAN_ROOM",
                "license": "Clean-Room-Facts",
            }
        )
    _write_csv(CORPUS_DIR / "bullion_refiners.csv", ref_fields, ref_rows)

    # 13. storage_fit.csv (Part 13)
    st_hdr = [k for k in wb["part13"][0].keys()] + ["source_name", "license"]
    st_rows = [{**r, "source_name": "STACKER_STASH_CLEAN_ROOM", "license": "Clean-Room-Facts"} for r in wb["part13"]]
    _write_csv(CORPUS_DIR / "storage_fit.csv", st_hdr, st_rows)

    # 14. fractional_cards.csv (Part 14 repaired: WALLET_SNAP_25X1G, no scientific notation, GRAIN_TRIO_1GR normalized)
    fc_hdr = [k for k in wb["part14"][0].keys()] + ["source_name", "license"]
    fc_rows: list[dict[str, str]] = []
    for r in wb["part14"]:
        rec = dict(r)
        if rec.get("item_id") == "WALLET_SNAP_24X1G":
            rec["item_id"] = "WALLET_SNAP_25X1G"
            rec["product_line"] = "25_Slot_Multicard"
            rec["labeled_weight"] = "25x1"
            rec["exact_grams"] = "25.0"
            rec["exact_troy_oz"] = "0.80376866"
        if rec.get("item_id") == "GRAIN_TRIO_1GR":
            rec["labeled_weight"] = "3"
            rec["security_and_verification_notes"] = (
                "1+1+1 grains: contains 3 distinct 1-grain ingots (Au + Ag + Pt); split melt math by metal"
            )
        rec["exact_troy_oz"] = _normalize_decimal_str(rec.get("exact_troy_oz", ""))
        rec["exact_grams"] = _normalize_decimal_str(rec.get("exact_grams", ""))
        rec["source_name"] = "STACKER_STASH_CLEAN_ROOM"
        rec["license"] = "Clean-Room-Facts"
        fc_rows.append(rec)
    _write_csv(CORPUS_DIR / "fractional_cards.csv", fc_hdr, fc_rows)

    # 15. collector_sets.csv (Part 15 repaired; 2000-P Cheerios; clean integer total_slots)
    cs_hdr = [k for k in wb["part15"][0].keys()] + ["source_name", "license"]
    cs_rows: list[dict[str, str]] = []
    for r in wb["part15"]:
        rec = dict(r)
        sid = rec.get("set_id", "")
        if sid in PART15_REPAIRS:
            rec.update(PART15_REPAIRS[sid])
        rec["total_slots"] = _clean_float_int(rec.get("total_slots", ""))
        rec["years_covered"] = _clean_float_int(rec.get("years_covered", ""))
        rec["source_name"] = "STACKER_STASH_CLEAN_ROOM"
        rec["license"] = "Clean-Room-Facts"
        cs_rows.append(rec)
    _write_csv(CORPUS_DIR / "collector_sets.csv", cs_hdr, cs_rows)

    # 16. dealer_rules.csv (Extended non-world/non-card rows incl. repaired Row 57 DEALER_OPS)
    dr_hdr = [k for k in wb["extended"][0].keys()] + ["source_name", "license"]
    dr_rows: list[dict[str, str]] = []
    for r in wb["extended"]:
        rec = _clean_extended_row57(r)
        rt = rec.get("record_type", "").upper()
        if rt in {"WORLD_COIN", "ANCIENT_COIN", "ANCIENT", "WORLD COIN", "TRADING_CARD", "CARD_SLAB"}:
            continue
        for yr_k in ("year_start", "year_end"):
            if yr_k in rec:
                rec[yr_k] = _clean_float_int(rec[yr_k])
        rec["source_name"] = "STACKER_STASH_CLEAN_ROOM"
        rec["license"] = "Clean-Room-Facts"
        dr_rows.append(rec)
    _write_csv(CORPUS_DIR / "dealer_rules.csv", dr_hdr, dr_rows)

    # 17. manifest.yaml (clean flat/indented YAML readable by stdlib parser)
    manifest_yaml = "\n".join(
        [
            f'schema_version: "{SCHEMA_VERSION}"',
            f'bundle_version: "{BUNDLE_VERSION}"',
            'policy: "facts-only-no-static-usd-prices"',
            "tables:",
            f'  - name: metallurgy_specs\n    file: metallurgy_specs.csv\n    rows: {len(met_rows)}\n    license: Public-Domain',
            f'  - name: coin_master_catalog\n    file: coin_master_catalog.csv\n    rows: {len(kd_rows)}\n    license: Clean-Room-Facts',
            f'  - name: varieties_and_errors\n    file: varieties_and_errors.csv\n    rows: {len(var_rows)}\n    license: Clean-Room-Facts',
            f'  - name: slab_and_barcode_rules\n    file: slab_and_barcode_rules.csv\n    rows: {len(SLAB_AND_BARCODE_RULES)}\n    license: Clean-Room-Facts',
            f'  - name: pmd_rules\n    file: pmd_rules.csv\n    rows: {len(pmd_rows)}\n    license: Clean-Room-Facts',
            f'  - name: us_series\n    file: us_series_master.csv\n    rows: {len(us_rows)}\n    license: Public-Domain',
            f'  - name: modern_bullion\n    file: modern_bullion.csv\n    rows: {len(mb_rows)}\n    license: Public-Domain',
            f'  - name: counterfeit_diagnostics\n    file: counterfeit_diagnostics.csv\n    rows: {len(cf_rows)}\n    license: Clean-Room-Facts',
            f'  - name: world_ancient\n    file: world_ancient_taxonomy.csv\n    rows: {len(wa_rows)}\n    license: CC-BY-SA-4.0',
            f'  - name: banknotes\n    file: banknote_rules.csv\n    rows: {len(bn_rows)}\n    license: Public-Domain',
            f'  - name: cards_ocr\n    file: cards_ocr.csv\n    rows: {len(c_rows)}\n    license: Clean-Room-Facts',
            f'  - name: bullion_refiners\n    file: bullion_refiners.csv\n    rows: {len(ref_rows)}\n    license: Clean-Room-Facts',
            f'  - name: storage_fit\n    file: storage_fit.csv\n    rows: {len(st_rows)}\n    license: Clean-Room-Facts',
            f'  - name: fractional_cards\n    file: fractional_cards.csv\n    rows: {len(fc_rows)}\n    license: Clean-Room-Facts',
            f'  - name: collector_sets\n    file: collector_sets.csv\n    rows: {len(cs_rows)}\n    license: Clean-Room-Facts',
            f'  - name: dealer_rules\n    file: dealer_rules.csv\n    rows: {len(dr_rows)}\n    license: Clean-Room-Facts',
            "",
        ]
    )
    (CORPUS_DIR / "manifest.yaml").write_text(manifest_yaml, encoding="utf-8")
    print(f"Exported 16 normalized corpus CSV tables + manifest.yaml to {CORPUS_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
