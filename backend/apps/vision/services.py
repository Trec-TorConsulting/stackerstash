from __future__ import annotations

import base64
import io
import json
import logging
import os
import re
import time
from decimal import ROUND_HALF_UP, Decimal
from statistics import median
from typing import Any

import httpx
from django.conf import settings
from django.core.cache import cache
from PIL import Image
from pillow_heif import register_heif_opener

from apps.accounts.models import (
    ProviderCredential,
    Workspace,
    resolve_workspace_secret,
    validate_ollama_url,
)
from apps.catalog.models import CollectionItem

from .models import IdentificationJob
from .ocr import (
    extract_barcode_hint,
    extract_barcode_payloads,
    extract_text_from_images,
    parse_ocr_numismatic_hints,
)

register_heif_opener()

logger = logging.getLogger(__name__)

GEMINI_VISION_MODELS: tuple[str, ...] = (
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-3.5-flash-lite",
)
GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
# Groq retired llama-3.2-*-vision-preview (Apr 2025) and llama-4-scout (Jul 2026).
# Current multimodal model: qwen/qwen3.8-27b. llama-3.3-70b-versatile is enterprise-only.
GROQ_VISION_MODELS: tuple[str, ...] = (
    "qwen/qwen3.8-27b",
)
GROQ_VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "qwen/qwen3.8-27b")
GROQ_TEXT_MODEL = os.getenv("GROQ_TEXT_MODEL", "openai/gpt-oss-120b")
OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
# Prefer free multimodal endpoints first; paid Qwen VL remains as a last resort.
OPENROUTER_VISION_MODELS: tuple[str, ...] = (
    "nvidia/nemotron-3.5-super-vl:free",
    "openrouter/free",
    "qwen/qwen2.5-vl-72b-instruct",
)
OPENROUTER_VISION_MODEL = os.getenv(
    "OPENROUTER_VISION_MODEL", "nvidia/nemotron-3.5-super-vl:free"
)
OPENROUTER_TEXT_MODELS: tuple[str, ...] = (
    "openrouter/free",
    "meta-llama/llama-3.3-70b-instruct",
)
OPENROUTER_TEXT_MODEL = os.getenv("OPENROUTER_TEXT_MODEL", "openrouter/free")
OPENAI_COMPAT_MAX_TOKENS = int(os.getenv("OPENAI_COMPAT_MAX_TOKENS", "1024"))
OPENAI_CHAT_URL = "https://api.openai.com/v1/chat/completions"
OPENAI_VISION_MODELS: tuple[str, ...] = (
    "gpt-4o-mini",
    "gpt-4o",
)
OPENAI_VISION_MODEL = os.getenv("OPENAI_VISION_MODEL", "gpt-4o-mini")
OPENAI_TEXT_MODEL = os.getenv("OPENAI_TEXT_MODEL", "gpt-4o-mini")
ANTHROPIC_MESSAGES_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VISION_MODELS: tuple[str, ...] = (
    "claude-sonnet-4-20250514",
    "claude-3-5-haiku-latest",
)
ANTHROPIC_VISION_MODEL = os.getenv("ANTHROPIC_VISION_MODEL", "claude-sonnet-4-20250514")
ANTHROPIC_TEXT_MODEL = os.getenv("ANTHROPIC_TEXT_MODEL", "claude-3-5-haiku-latest")

IDENTIFICATION_PROMPT = """You are an expert numismatist, paper-currency specialist, trading-card authenticator, and precious-metals bullion appraiser.
Analyze the provided image(s) of a collectible or bullion item (which may be a coin, paper banknote, bar/ingot such as Geiger or 1kg copper, round, coin flip, trading/TCG/sports card, or PCGS/NGC/PMG/CACG/ANACS/PSA/BGS/CGC/SGC/TAG graded slab).

Return ONLY valid JSON with these exact keys:
{
  "category": "COIN|PAPER|BAR|ROUND|CARD|SLAB|OTHER",
  "title": "concise descriptive title",
  "country": "",
  "year": "",
  "mint_or_refiner": "",
  "denomination": "",
  "series": "",
  "metal_type": "NONE|GOLD|SILVER|PLATINUM|PALLADIUM|COPPER|CLAD|NICKEL|BRONZE|BRASS|TITANIUM|STEEL|ZINC|ALUMINUM",
  "weight_value": 0,
  "weight_unit": "OZ_T|G|KG|OZ_AVDP",
  "purity": 0.999,
  "grading_service": "NONE|PCGS|NGC|PMG|PCGS_BANKNOTE|CACG|ANACS|ICG|SEGS|PSA|BGS|CGC|SGC|TAG|OTHER",
  "cert_number": "",
  "grade": "",
  "slab_designation": "",
  "variety": "",
  "error_type": "",
  "estimated_grade": "",
  "serial_number": "",
  "card_game": "",
  "set_name": "",
  "set_code": "",
  "card_number": "",
  "rarity": "",
  "card_finish": "",
  "card_edition": "",
  "language": "",
  "raw_condition": "",
  "estimated_value_usd": 0,
  "ai_confidence": 0.0,
  "notes": "",
  "authenticity": {
    "is_physical_item": true,
    "is_pic_of_pic": false,
    "is_synthetic_or_edited": false,
    "front_back_consistent": true,
    "warnings": []
  }
}

Strict rules:
- Read and transcribe ALL visible inscriptions/legends on both faces (including curved rim text and rotated or upside-down text) before identifying. NEVER invent a year, denomination, mint, silver purity, or historical person that contradicts or is absent from the visible text.
- For tokens and exonumia (arcade, amusement, laundromat, car wash, transit, or merchant tokens—especially items bearing "NO CASH VALUE", "GOOD FOR...", business names, street addresses, or city/state names): set "category" to "OTHER", "denomination" to "", "metal_type" to "NONE" (unless precious metal fineness is explicitly stamped), and "weight_value" to 0. Do NOT force-fit merchant/arcade tokens into US Mint coins or political medals.
- NEVER invent or guess a cert_number or serial_number. Only populate them if clearly legible in the image or barcode hint.
- Check carefully whether the image shows a real physical item vs. a photo of a screen/monitor, a printed photo, a screenshot, or a synthetic/edited image. Set authenticity flags and add concise warnings if suspicious.
- If the item is encapsulated in a third-party grading slab (PCGS, NGC, PMG, PCGS Banknote, CACG, ANACS, ICG, SEGS, PSA, BGS, CGC, SGC, TAG, etc.), set "category" to "SLAB", populate "grading_service", "grade", "cert_number" (the slab certification/registry number), and "slab_designation" (e.g., First Strike, Early Releases, DCAM, UCAM, PL, DMPL, EPQ, PPQ, Star, CAC, Pedigree, Gem Mint, Pristine). PCGS labels print the coin spec and the certification number as spec/cert (for example 5875.64/53646429). Put only the digits after the slash in "cert_number". For NGC and PMG slabs, "cert_number" is ALWAYS the hyphenated number printed on the FRONT label above the barcode (6-8 digits, hyphen, 3 digits, e.g., 8166626-027); NEVER use the 8-digit security/hologram serial printed under the QR code on the BACK of an NGC slab (e.g., 35665973).
- STRICT ANTI-HALLUCINATION SLAB RULE: ONLY set "grading_service" to "PCGS", "NGC", "CACG", "ANACS", "ICG", "SEGS", "PMG", "PSA", "BGS", "CGC", "SGC", or "TAG" if that EXACT company name or logo is visibly legible on the slab label! Third-tier or unbranded holders (such as SGS / Star Grading Service with eagle/flag labels and 15-20 digit barcodes, NNC, INB, PCI) MUST use "grading_service": "OTHER". NEVER insert hyphens into barcodes that do not visibly have hyphens. Coins in round acrylic capsules or 2x2 flips are raw coins ("category": "COIN", "grading_service": "NONE", "cert_number": ""), NOT graded slabs.
- CANONICAL SOVEREIGN BULLION RULE: For 1 oz sovereign bullion coins (American Silver Eagle, American Gold Eagle, American Gold Buffalo, Canadian Maple Leaf, British Britannia, Austrian Philharmonic, South African Krugerrand), ALWAYS set weight_value=1.0 and weight_unit="OZ_T" (NEVER "31.1 G"), use the official year printed on the coin/holder, and use canonical series/titles like "2026 American Silver Eagle" (without trailing "$1" or "1 oz").
- FRACTIONAL US COIN vs. SILVER EAGLE RULE: NEVER classify a US Quarter (25C / Washington / 50 State / ATB Quarter), Half Dollar (50C), Dime (10C), Nickel (5C), or Cent (1C) — including Silver Proof quarters in PCGS/NGC slabs labeled "25C" and "Silver" — as an "American Silver Eagle". An American Silver Eagle is strictly a $1 (One Dollar) 1 oz .999 silver bullion coin; a 25C Silver Proof slab is a 90% silver (1992-2018, 6.25g) or 99.9% silver (2019+, 6.343g) Quarter.
- 2026 US SEMIQUINCENTENNIAL (1776~2026) COINS & DESIGNER INITIALS: Read visible denomination and motto inscriptions carefully (e.g., ONE DIME, HALF DOLLAR, LIBERTY OVER TYRANNY, 1776~2026). Do NOT default a US coin with Liberty and an eagle to an American Silver Eagle ($1) unless ONE DOLLAR and 1 OZ FINE SILVER are inscribed; a 2026 circulating coin with Liberty + 1776~2026 obverse and an eagle + ONE DIME / LIBERTY OVER TYRANNY reverse is the 2026 Emerging Liberty Dime (10 Cents). Never put designer/engraver initials (CAC, FA, FG, JS, JF, VDB) into mint_or_refiner or mint_mark; US mint marks are P, D, S, or W.
- PRIVY MARKS, MINT ERRORS & DIE VARIETIES: Carefully inspect obverse and reverse fields for any visible privy marks, mint errors, or die varieties (e.g., DDO/DDR Doubled Die, RPM/OMM, Off-Center, Broadstrike, Wrong Planchet, Cud, Clipped Planchet, Missing Edge Lettering). Record any visibly observed privy/variety in "variety" (and include it in "title"), and any mint error in "error_type".
- For trading cards, Pokémon cards, Magic: The Gathering, Yu-Gi-Oh!, Lorcana, One Piece, or sports cards (Topps, Panini, Upper Deck, Bowman, etc.): set "category" to "CARD" (or "SLAB" if inside a PSA/BGS/CGC/SGC/TAG slab), default "metal_type" to "NONE" and "weight_value" to 0 for paper/cardstock, BUT if the card is an actual precious-metal card (solid gold/silver/copper metal card, minted metal collectible, stated troy weight or .999 fineness on the card/COA), set metal_type/weight/purity accordingly and keep category="CARD". Do not confuse finish names like "Gold Parallel" or "Gold Holofoil" with actual metal content. Populate "card_game" (e.g. "Pokémon", "Magic: The Gathering", "Basketball", "Baseball", "Football"), "set_name" (including insert/subset name like "Quest for the Crown"), "set_code", "card_number" (e.g. "4/102", "256", "QC-7"), "serial_number" (for numbered parallels like "0644/2026" or "15/99" on front or back), "rarity", "card_finish" (Holo, Reverse Holo, Full Art, Alt Art, Foil, Refractor, Gold Parallel, Rookie Card / RC, etc.), "card_edition" (1st Edition, Shadowless, Unlimited, etc.), "language", and "raw_condition" (NM, LP, MP, HP, DMG) if ungraded.
- SERIAL NUMBERS (ALL CATEGORIES): Whenever ANY scanned item—paper currency/banknotes (including US dollar bills, star notes, Goldbacks, Silverbacks, and slabbed banknotes), bullion bars, coins, rounds, medals, CoA/assay cards, trading cards, or slabs—displays a visible serial number, control number, or numbered edition (e.g. "0142/1000"), ALWAYS transcribe it into "serial_number" (separate from any grading-slab "cert_number").
- GEIGER EDELMETALLE SILVER BAR SERIAL NUMBER RULE: Geiger Edelmetalle silver bars ALWAYS carry a unique stamped serial number on the reverse (back) (e.g. "A 1234567", "A1234567", "B0123456", or stamped digits on the textured LEV/Schloss Güldengossa reverse or matching assay card). ALWAYS inspect the reverse image carefully and transcribe the stamped serial number into "serial_number" (normalized without extra internal spaces when clear). Never confuse ".999" fineness, year, or weight ("1 OZ", "100 G", "10 OZ", "1 KG") with a serial number.
- For Goldbacks (gold foil voluntary currency notes): read the visible denomination, state, year, and serial number printed on the note, set category="PAPER", metal_type="GOLD", purity=0.9999, weight_unit="OZ_T", and let the corpus resolve exact fine gold weight from the denomination.
- For micro / fractional precious-metal ROUNDS and tiny capsule pieces: ALWAYS read stamped weight legends (e.g. "1/500 OZT", "1/1000 oz", "0.5g", "1g") before outputting fields. Set category="ROUND", weight_unit to match the stamp (OZ_T for troy fractions, G for gram stamps), purity from the stamp, and put the stamped fraction into "denomination". NEVER invent 1 oz bullion weight when a fractional legend is visible.
- CRITICAL WEIGHT & METAL ACCURACY RULE: Weight and metal type come from the exact stamped legend—NEVER invert or drop a fraction denominator:
  * Metric bars & coins: `1 KG` / `1 Kilogram` / `1000g` bars use `weight_value=1.0`, `weight_unit="KG"`; gram stamps use `weight_unit="G"`.
  * Avoirdupois Copper bullion (`1 AVDP OZ`, `1 Pound` / `1 LB`): set `metal_type="COPPER"`, `weight_unit="OZ_AVDP"`, and NEVER misclassify copper as `GOLD` or `SILVER`.
- For pieces housed in a cardboard 2x2 or plastic 2x2 coin flip: the subject is the piece, not the holder. If a double-pocket plastic flip contains a paper ID/grade/price insert in the second pocket, read any grade/variety notes into "estimated_grade"/"variety"/"notes" and NEVER classify the paper insert as a banknote. Note the holder in "notes". If a circulating denomination is visible (cent, nickel, dime, quarter, half dollar, or dollar), set category="COIN" and do NOT copy handwritten fineness or troy weight off the cardboard/insert.
- For Details / Genuine / problem-coin slabs (e.g. "UNC Details", "AU Details", "Cleaned", "Questionable Color", "Environmental Damage", "Genuine"): preserve the exact "Details" or "Genuine" wording in "grade" and the reason in "slab_designation" — NEVER strip it to a straight numeric MS/PF grade.
- Never invent catalog specifications (mintage, diameter, thickness, edge type, designer, or composition) that are not visibly printed on the item, its holder, or its Assay/CoA card. If candidates are supplied below, choose one `selected_issue_id`, a `shortlist_issue_ids` list, or leave empty when none fits.
- If the item is packaged in an Assay Card, Certificate of Authenticity (CoA) card, or Proof Set, treat the printed specifications on the card/CoA (Issuing Country, Year, Face Value, Metal, Fineness/Purity, Weight, Mintage, Serial Number) as authoritative over any design-name guess, and set "category" to "COIN" (or "BAR" if a bar) rather than "ROUND".
- Put certified slab grades in "grade" ONLY if it is a third-party slab; put raw/unverified condition estimates in "estimated_grade".
- Distinguish US coins by portrait and reverse: Washington Quarter has George Washington + spread-wing eagle + QUARTER DOLLAR; Roosevelt Dime has FDR + torch + ONE DIME. Pre-1965 US dimes, quarters, and half dollars (1964 and earlier) are 90% SILVER, never CLAD.
- CANONICAL NAMING CONVENTION (REQUIRED FOR `title`):
  * `COIN` & `SLAB`: `{Year}[-{Mint}] {Series/Program} [{Denomination}][ ({Finish/Variety})]` (e.g. `2026-D Semiquincentennial Half Dollar`, `2002-S Ohio State Quarter (Proof)`, `1881-S Morgan Silver Dollar`). Never put holder packaging (`2x2`, `flip`) or grader codes (`PCGS MS65`) in `title`.
  * `BAR` & `ROUND`: `{Weight} {Metal} {Bar|Round} - {Mint/Brand}[ ({Series})]` using `oz` for troy, `oz AVDP` for avoirdupois base metals, `g` / `kg` for metric (e.g. `1 oz Silver Bar - Geiger Edelmetalle`, `1 oz AVDP Copper Round - Wild West Bullion`).
  * `PAPER`: `[{Country} ]{Year|ND} {Denomination} {Series/Type}[ ({Fr#/Pick#})]` (e.g. `1935-A $1 Silver Certificate (Fr. 1608)`).
  * `CARD`: `{Year} {Brand/Set} #{CardNumber} {Player/Subject}[ ({Parallel/RC})]` (e.g. `2019 Panini Prizm #153 Shohei Ohtani (Orange Diamond RC)`).
- Set "ai_confidence" between 0.0 and 1.0.
"""

OLLAMA_IDENTIFICATION_PROMPT = """Identify this collectible (coin, banknote/Goldback, bullion bar/round, trading/sports card, or graded slab).
Return ONLY a compact JSON object with applicable keys (omit empty, null, or zero fields):
{"category":"COIN|PAPER|BAR|ROUND|CARD|SLAB|OTHER","title":"","country":"","year":"","mint_or_refiner":"","denomination":"","series":"","metal_type":"NONE|GOLD|SILVER|PLATINUM|PALLADIUM|COPPER|CLAD|NICKEL|BRONZE|BRASS|TITANIUM|STEEL|ZINC|ALUMINUM","weight_value":0,"weight_unit":"OZ_T|G|KG|OZ_AVDP","purity":0.999,"grading_service":"NONE|PCGS|NGC|PMG|PCGS_BANKNOTE|CACG|ANACS|ICG|SEGS|PSA|BGS|CGC|SGC|TAG|OTHER","cert_number":"","grade":"","serial_number":"","ai_confidence":0.0}
Optional keys (ONLY include when visibly present): slab_designation, variety, error_type, estimated_grade, card_game, set_name, set_code, card_number, rarity, card_finish, card_edition, language, raw_condition, estimated_value_usd, notes.
Rules:
- Read visible inscriptions carefully (denomination like ONE DIME, FIVE CENTS, QUARTER DOLLAR, HALF DOLLAR, ONE DOLLAR; dual dates like 1776~2026; mint marks P/D/S/W; and mottos like LIBERTY OVER TYRANNY). Never put designer initials (CAC, FA, FG, JS, JF, VDB) in mint_or_refiner; never invent years, mints, cert_numbers, or serial_numbers.
- Do NOT default a US coin with Liberty + an eagle to American Silver Eagle ($1) unless ONE DOLLAR and 1 OZ FINE SILVER are inscribed; 2026 US Semiquincentennial (1776~2026) circulating coins include the "2026 Emerging Liberty Dime" (ONE DIME / LIBERTY OVER TYRANNY, CLAD — never American Women Quarters).
- Distinguish US coins by portrait and reverse: Washington Quarter has George Washington + spread-wing eagle + QUARTER DOLLAR; Roosevelt Dime has FDR + torch + ONE DIME. Pre-1965 US dimes, quarters, and half dollars (1964 and earlier) are SILVER, never CLAD.
- Only set grading_service to a major grader if that name/logo is visibly legible; for PCGS spec/cert labels put only digits after the slash in cert_number; for NGC/PMG slabs use ONLY the hyphenated front-label cert (e.g. 8166626-027), never the 8-digit back-hologram number under the QR code; preserve Details/Genuine grades.
- Transcribe visible serial numbers (banknotes, Geiger/bullion bars, COAs, numbered cards) into serial_number.
- Keep stamped fractional/metric/AVDP weights accurate; Goldbacks are PAPER GOLD 0.9999 OZ_T.
- Circulating coins in 2x2 flips keep category=COIN (not bullion). Paper trading cards keep metal_type=NONE.
"""


def _build_ollama_prompt(full_prompt: str, max_tail_chars: int = 1600) -> str:
    """Keep Ollama vision requests comfortably within a 4096-token context window."""
    if full_prompt.startswith(IDENTIFICATION_PROMPT):
        tail = full_prompt[len(IDENTIFICATION_PROMPT) :].strip()
        if tail:
            return f"{OLLAMA_IDENTIFICATION_PROMPT}\n{tail[:max_tail_chars]}\n"
        return OLLAMA_IDENTIFICATION_PROMPT
    return full_prompt[: len(OLLAMA_IDENTIFICATION_PROMPT) + max_tail_chars]


def _get_secret(workspace: Workspace, provider: str) -> str:
    return resolve_workspace_secret(workspace, provider)


def _extract_json_block(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    start = cleaned.find("{")
    if start == -1:
        raise ValueError("LLM response did not contain a JSON object.")
    parsed, _ = json.JSONDecoder().raw_decode(cleaned[start:])
    return parsed


_PCGS_SPEC_CERT_RE = re.compile(r"\d{3,7}\.\d{1,2}/(\d{7,10})")


_NGC_DOT_CERT_RE = re.compile(r"^(\d{6,8})\.(\d{3})$")


def _coerce_cert_number(raw_cert: str, grading_service: str = "") -> str:
    """Keep a cert that passes validation (including service-specific format rules).

    PCGS labels print the coin spec and the cert together (5875.64/53646429).
    The slash fails cert validation, so the cert digits after the slash are kept.
    For NGC/PMG, Unicode dashes and dot-for-hyphen OCR errors are normalized to
    ``-`` and non-conforming numbers (such as 8-digit reverse hologram serials
    like ``35665973``) are rejected.
    """
    text = re.sub(r"[–—]", "-", (raw_cert or "").strip())
    if not text:
        return ""
    from config.safe_http import validate_cert_number

    from .barcode_parser import is_valid_cert_number_for_service

    svc = (grading_service or "").strip().upper()
    candidates: list[str] = []
    slash = _PCGS_SPEC_CERT_RE.search(text)
    if slash:
        candidates.append(slash.group(1))
    if svc in {"NGC", "PMG"}:
        dot_m = _NGC_DOT_CERT_RE.fullmatch(text)
        if dot_m:
            candidates.append(f"{dot_m.group(1)}-{dot_m.group(2)}")
    if text not in candidates:
        candidates.append(text)
    for candidate in candidates:
        if svc in {"NGC", "PMG"} and not is_valid_cert_number_for_service(svc, candidate):
            continue
        try:
            return validate_cert_number(candidate)
        except ValueError:
            continue
    return ""


def _looks_like_precious_metal_card(candidate: dict[str, Any]) -> bool:
    """True only for solid metal collectible cards — not foil/parallel finish names."""
    metal = str(candidate.get("metal_type") or "NONE").upper()
    if metal not in {"GOLD", "SILVER", "PLATINUM", "PALLADIUM", "COPPER"}:
        return False
    try:
        weight = float(candidate.get("weight_value") or 0)
    except (TypeError, ValueError):
        weight = 0.0
    try:
        purity = float(candidate.get("purity") or 0)
    except (TypeError, ValueError):
        purity = 0.0
    unit = str(candidate.get("weight_unit") or "OZ_T").upper()
    text = " ".join(
        str(candidate.get(k) or "")
        for k in ("title", "notes", "denomination", "series", "set_name", "card_finish")
    )
    if re.search(r"\b(gold\s+parallel|holofoil|holo\s+foil|refractor)\b", text, re.I):
        return False
    if re.search(r"\b(metal\s+card|minted\s+metal|\.9999?|troy|ozt)\b", text, re.I):
        return weight > 0 and purity >= 0.9
    # Explicit small precious weight (reject the common AI default of 1 oz + .999).
    if unit == "G" and 0 < weight <= 50 and purity >= 0.9:
        return True
    if unit in {"OZ_T", "OZ"} and 0 < weight < 1 and purity >= 0.9:
        return True
    return False


_CIRCULATING_CENT_FACE_RE = re.compile(r"\b(?:cents?|penny|lincoln|memorial)\b", re.I)
_ILLEGIBLE_MINT_RE = re.compile(r"^(?:|\?+|illegible|unclear|unknown|n/?a|none|unreadable)$", re.I)
_TYPE_VARIETY_RE = re.compile(r"\btype\s*[12]\b", re.I)
_LINCOLN_MEMORIAL_COPPER = {
    "gross_weight_grams": 3.11,
    "diameter_mm": 19.05,
    "composition": "95% Copper, 5% Tin/Zinc",
}

_COIN_CONTEXT_RE = re.compile(
    r"\b(?:cent|penny|nickel|dime|quarter|dollar|half\s*dollar|wheat|buffalo|jefferson|"
    r"roosevelt|lincoln|sacagawea|kennedy|washington|5\s*c(?:ents?)?|10\s*c|25\s*c|50\s*c)\b",
    re.I,
)
_PLATED_RE = re.compile(
    r"\b(?:\d{1,2}\s*k(?:t|arat)?\s+)?gold[-\s]?plated\b|\bplated\b|\bgold\s+plate\b",
    re.I,
)
_YEAR_RANGE_RE = re.compile(r"^\s*(1[7-9]\d{2}|20[0-3]\d)\s*[-–—/]\s*(1[7-9]\d{2}|20[0-3]\d)\s*$")


def _looks_like_coin_context(raw: dict[str, Any]) -> bool:
    text = " ".join(
        str(raw.get(k) or "")
        for k in ("title", "notes", "denomination", "series", "category")
    )
    return bool(_COIN_CONTEXT_RE.search(text))


def _normalize_year_value(year: str, notes: str = "") -> tuple[str, str]:
    """Collapse wartime ranges like 1942-1945 to the start year; keep notes."""
    raw = str(year or "").strip()
    if not raw:
        return "", notes
    m = _YEAR_RANGE_RE.match(raw)
    if m:
        start, end = m.group(1), m.group(2)
        note_line = f"Date range on label: {start}-{end}."
        merged = notes.strip()
        if note_line.lower() not in merged.lower():
            merged = f"{merged}\n{note_line}".strip() if merged else note_line
        return start, merged
    # Strip non-digits after first 4-digit year (avoid 19421945 from int(re.sub)).
    m4 = re.search(r"(1[7-9]\d{2}|20[0-3]\d)", raw)
    return (m4.group(1) if m4 else raw[:4] if raw[:4].isdigit() else raw), notes


def _sanitize_identify_user_warning(warning: str | None, provider_errors: list[str] | None = None) -> str:
    """Keep ID UI notices short — do not dump cascade/OCR-skip telemetry."""
    text = str(warning or "").strip()
    cascade_bits = provider_errors or []
    looks_like_cascade = bool(
        cascade_bits
        or re.search(
            r"OCR fallback skipped|time budget exhausted|quota cooldown|HTTP 429|Vision AI unavailable",
            text,
            re.I,
        )
    )
    if not text:
        return ""
    if looks_like_cascade:
        if re.search(r"manual|verify|complete item details", text, re.I):
            return "AI identification is busy or rate-limited. Details were left for you to verify."
        return "AI identification had trouble with providers just now. Please verify details."
    # Truncate oversized joined error dumps
    if len(text) > 180:
        return text[:177].rstrip() + "…"
    return text


def _face_blob(candidate: dict[str, Any]) -> str:
    return " ".join(
        str(candidate.get(k) or "") for k in ("title", "denomination", "series")
    )


def _is_circulating_cent_face(candidate: dict[str, Any], *, is_card: bool) -> bool:
    if is_card:
        return False
    return bool(_CIRCULATING_CENT_FACE_RE.search(_face_blob(candidate)))


def _mint_is_illegible(value: str) -> bool:
    return bool(_ILLEGIBLE_MINT_RE.match(str(value or "").strip()))


def _clear_circulating_cent_bullion(candidate: dict[str, Any], *, saw_flip: bool) -> None:
    """A cent is not a flipper round. Drop invented precious-metal weight and a wrong 1979 dollar title."""
    if str(candidate.get("metal_type") or "").upper() in {"GOLD", "SILVER", "COPPER"}:
        candidate["metal_type"] = "NONE"
    candidate["purity"] = 0.0
    unit = str(candidate.get("weight_unit") or "").upper()
    if unit in {"OZ_T", "OZ", "TROY", ""}:
        candidate["weight_value"] = 0
        candidate["weight_unit"] = "G"
    candidate.pop("fractional_metal_key", None)

    notes = str(candidate.get("notes") or "")
    notes = re.sub(r"\.9999?\b", "", notes, flags=re.I)
    notes = re.sub(r"\b\d+(?:\.\d+)?\s*(?:ozt|oz\.?\s*t|troy(?:\s+oz)?)\b", "", notes, flags=re.I)
    if saw_flip or re.search(r"\b2\s*x\s*2\b|\bflips?\b", notes, re.I):
        if not re.search(r"\b2\s*x\s*2\b", notes, re.I):
            notes = f"{notes}\nHoused in a 2x2.".strip()
        if not candidate.get("holder_type"):
            if re.search(r"\b(?:PVC|VINYL)\b", notes, re.I):
                candidate["holder_type"] = "PLASTIC_2X2_PVC"
                candidate["holder_material"] = "PVC"
                candidate["pvc_risk"] = True
            elif re.search(r"\b(?:SAFLIP|MYLAR|PLASTIC\s+2\s*x\s*2)\b", notes, re.I):
                candidate["holder_type"] = "PLASTIC_2X2_MYLAR"
                candidate["holder_material"] = "MYLAR"
                candidate["pvc_risk"] = False
            else:
                candidate["holder_type"] = "CARDBOARD_2X2"
                candidate["holder_material"] = "CARDBOARD_MYLAR"
                candidate["pvc_risk"] = False
    candidate["notes"] = re.sub(r"[ \t]{2,}", " ", notes).strip()

    year = str(candidate.get("year") or "")
    if year == "1979":
        mint = str(candidate.get("mint_mark") or "")
        illegible = _mint_is_illegible(mint)
        if illegible:
            candidate["mint_mark"] = ""
            if _TYPE_VARIETY_RE.search(str(candidate.get("variety") or "")):
                candidate["variety"] = ""
            candidate["title"] = "1979 Lincoln Memorial Cent"
        elif mint:
            candidate["title"] = f"1979-{mint.strip().upper()} Lincoln Memorial Cent"
        else:
            candidate["title"] = "1979 Lincoln Memorial Cent"
        candidate["series"] = "Lincoln Memorial Cent"
        candidate["denomination"] = "1 Cent"
        if not str(candidate.get("country") or "").strip():
            candidate["country"] = "United States"


def _apply_lincoln_memorial_copper_specs(candidate: dict[str, Any]) -> None:
    """Fill 1959–1982 copper memorial specs. 1982 stays blank unless the match names the alloy."""
    if not _is_circulating_cent_face(candidate, is_card=False):
        return
    try:
        year = int(str(candidate.get("year") or ""))
    except ValueError:
        return
    if year < 1959 or year > 1982:
        return
    blob = " ".join(
        str(candidate.get(k) or "") for k in ("title", "series", "composition", "notes")
    )
    if year == 1982:
        names_copper = bool(re.search(r"\b95\s*%|\bcopper\b", blob, re.I))
        names_zinc = bool(re.search(r"\bzinc\b", blob, re.I))
        if not names_copper or names_zinc:
            return
    candidate["gross_weight_grams"] = _LINCOLN_MEMORIAL_COPPER["gross_weight_grams"]
    candidate["diameter_mm"] = _LINCOLN_MEMORIAL_COPPER["diameter_mm"]
    candidate["composition"] = _LINCOLN_MEMORIAL_COPPER["composition"]
    candidate["metal_type"] = "NONE"
    candidate["purity"] = 0.0
    candidate.pop("fractional_metal_key", None)


def _normalize_candidate(
    raw: dict[str, Any],
    barcode_hint: str | None = None,
    *,
    ocr_text: str = "",
) -> dict[str, Any]:
    grading_service = str(raw.get("grading_service") or "NONE").upper()
    card_game = str(raw.get("card_game") or "").strip()
    coin_context = _looks_like_coin_context(raw)
    is_card = (
        str(raw.get("category") or "").upper() == "CARD"
        or bool(card_game)
        or (
            grading_service in {"PSA", "BGS", "CGC", "SGC", "TAG"}
            and not coin_context
            and str(raw.get("category") or "").upper() not in {"COIN", "SLAB", "FLIPPER"}
        )
    )

    raw_category = str(raw.get("category") or "").upper()
    year_norm, notes_norm = _normalize_year_value(str(raw.get("year") or ""), str(raw.get("notes") or ""))
    saw_flip = raw_category == "FLIPPER" or bool(
        re.search(r"\b2\s*x\s*2\b", f"{raw.get('notes') or ''} {raw.get('title') or ''}", re.I)
    )
    # 2x2 flips are packaging — intake category is the coin inside, never graded.
    if raw_category == "FLIPPER":
        raw_category = "COIN"

    if saw_flip or (raw_category and raw_category != "SLAB"):
        grading_service = "NONE"
        is_slab_or_graded = False
        safe_cert = ""
        safe_grade = ""
    else:
        is_slab_or_graded = raw_category == "SLAB" or grading_service not in {"NONE", "", "UNKNOWN"}
        raw_cert = str(raw.get("cert_number") or (barcode_hint or "")).strip() if is_slab_or_graded else ""
        safe_cert = _coerce_cert_number(raw_cert, grading_service=grading_service) if is_slab_or_graded else ""
        if is_slab_or_graded and not safe_cert and barcode_hint:
            safe_cert = _coerce_cert_number(str(barcode_hint), grading_service=grading_service)
        safe_grade = (raw.get("grade") or "") if is_slab_or_graded else ""

    purity_raw = raw.get("purity")
    try:
        purity_val = float(purity_raw) if purity_raw is not None else 0.0
    except (TypeError, ValueError):
        purity_val = 0.0

    candidate = {
        "category": raw_category or ("CARD" if is_card else "COIN"),
        "title": raw.get("title") or "",
        "country": raw.get("country") or "",
        "year": year_norm,
        "mint_or_refiner": raw.get("mint_or_refiner") or "",
        "denomination": raw.get("denomination") or "",
        "series": raw.get("series") or raw.get("set_name") or "",
        "metal_type": raw.get("metal_type") or "NONE",
        "weight_value": raw.get("weight_value") or 0,
        "weight_unit": raw.get("weight_unit") or "OZ_T",
        "purity": purity_val,
        "grading_service": grading_service,
        "cert_number": safe_cert,
        "grade": safe_grade,
        "slab_designation": (raw.get("slab_designation") or "") if is_slab_or_graded else "",
        "strike_designation": raw.get("strike_designation") or "NONE",
        "color_designation": raw.get("color_designation") or "NONE",
        "is_details_grade": bool(raw.get("is_details_grade") or False),
        "details_reason": raw.get("details_reason") or "NONE",
        "surface_problems": list(raw.get("surface_problems") or []),
        "cac_sticker": raw.get("cac_sticker") or "NONE",
        "slab_stickers": list(raw.get("slab_stickers") or []),
        "estimated_grade": raw.get("estimated_grade") or "",
        "serial_number": raw.get("serial_number") or "",
        "card_game": card_game,
        "set_name": str(raw.get("set_name") or "").strip(),
        "set_code": str(raw.get("set_code") or "").strip(),
        "card_number": str(raw.get("card_number") or "").strip(),
        "rarity": str(raw.get("rarity") or "").strip(),
        "card_finish": str(raw.get("card_finish") or "").strip(),
        "card_edition": str(raw.get("card_edition") or "").strip(),
        "language": str(raw.get("language") or "").strip(),
        "raw_condition": str(raw.get("raw_condition") or "").strip(),
        "estimated_value_usd": raw.get("estimated_value_usd") or 0,
        "ai_confidence": float(raw.get("ai_confidence") or 0.0),
        "notes": notes_norm,
        "diameter_mm": raw.get("diameter_mm"),
        "gross_weight_grams": raw.get("gross_weight_grams"),
        "thickness_mm": raw.get("thickness_mm"),
        "composition": raw.get("composition") or "",
        "edge_type": raw.get("edge_type") or "",
        "designer": raw.get("designer") or "",
        "mint_mark": raw.get("mint_mark") or "",
        "mintage": raw.get("mintage"),
        "is_key_date": bool(raw.get("is_key_date") or False),
        "variety": raw.get("variety") or "",
        "variety_candidates": raw.get("variety_candidates") or [],
        "spot_checks": raw.get("spot_checks") or [],
        "friedberg_number": raw.get("friedberg_number") or "",
        "pick_number": raw.get("pick_number") or "",
        "fancy_serial_tags": raw.get("fancy_serial_tags") or [],
        "vam_number": raw.get("vam_number") or "",
        "fs_number": raw.get("fs_number") or "",
        "error_type": raw.get("error_type") or "",
        "catalog_numbers": raw.get("catalog_numbers") if isinstance(raw.get("catalog_numbers"), dict) else {},
    }
    # Align nickel titles that Vision mislabels as 25 Cents / quarters.
    title_l = str(candidate["title"] or "")
    denom_l = str(candidate["denomination"] or "")
    if re.search(r"\bnickel\b", title_l, re.I) and re.search(r"\b25\s*c", denom_l, re.I):
        candidate["denomination"] = "5 Cents"
        candidate["title"] = re.sub(r"\b25\s*Cents?\b", "5 Cents", title_l, flags=re.I)
    if re.search(r"\bnickel\b", title_l, re.I) and re.search(r"\b25\s*cents?\b", title_l, re.I):
        candidate["title"] = re.sub(r"\b25\s*Cents?\b", "5 Cents", title_l, flags=re.I)
        if not denom_l or re.search(r"\b25\s*c", denom_l, re.I):
            candidate["denomination"] = "5 Cents"

    # Gold-plated novelties / steel wartime cents are not bullion.
    blob = " ".join(
        str(candidate.get(k) or "") for k in ("title", "notes", "series", "denomination")
    )
    if _PLATED_RE.search(blob) or (
        re.search(r"\bsteel\b", blob, re.I) and re.search(r"\b(?:cent|penny|wheat)\b", blob, re.I)
    ):
        if str(candidate.get("metal_type") or "").upper() in {"GOLD", "SILVER", "COPPER"}:
            candidate["metal_type"] = "NONE"
        candidate["purity"] = 0.0
        if float(candidate.get("weight_value") or 0) <= 0:
            candidate["weight_unit"] = "G"

    # Circulating US nickels (Buffalo / Jefferson non-war) are cupronickel — not copper .75 / .999.
    if re.search(r"\b(?:buffalo\s+nickel|jefferson\s+nickel|five\s+cents)\b", blob, re.I) and not re.search(
        r"\b(?:war(?:time)?\s+nickel|35%|silver\s+nickel|1942|1943|1944|1945)\b", blob, re.I
    ):
        if str(candidate.get("metal_type") or "").upper() in {"COPPER", "GOLD", "SILVER"}:
            candidate["metal_type"] = "NONE"
        if float(candidate.get("purity") or 0) >= 0.5:
            candidate["purity"] = 0.0

    if _is_circulating_cent_face(candidate, is_card=is_card):
        _clear_circulating_cent_bullion(candidate, saw_flip=saw_flip)

    from apps.catalog.canonical_identity import canonicalize_identity_candidate
    from apps.catalog.fractional_metal import normalize_fractional_metal_candidate
    from apps.catalog.goldback import normalize_goldback_candidate
    from apps.catalog.silverback import normalize_silverback_candidate
    from apps.catalog.us_circulating import normalize_us_circulating_candidate

    if not raw.get("cert_verified"):
        candidate = normalize_goldback_candidate(candidate)
        candidate = normalize_silverback_candidate(candidate)
        candidate = normalize_us_circulating_candidate(candidate)
        candidate = normalize_fractional_metal_candidate(candidate)
        candidate = canonicalize_identity_candidate(
            candidate,
            ocr_text=ocr_text,
            barcode_hint=barcode_hint,
        )
    # Paper/cardstock TCG & sports cards default to no metal. Keep bullion only when
    # the payload looks like a real precious-metal card (not "Gold Parallel" finishes).
    if is_card and not _looks_like_precious_metal_card(candidate):
        candidate["metal_type"] = "NONE"
        candidate["weight_value"] = 0
        candidate["purity"] = 0.0
        candidate.pop("fractional_metal_key", None)
    if not is_card and not raw.get("cert_verified"):
        _apply_lincoln_memorial_copper_specs(candidate)
    base_conf = float(candidate.get("ai_confidence") or 0.0)
    raw_fc = raw.get("field_confidences") if isinstance(raw.get("field_confidences"), dict) else {}
    field_confidences: dict[str, float] = {}
    for key, value in candidate.items():
        if key in ("field_confidences", "notes") or value in (None, "", [], {}, 0, 0.0):
            continue
        if key in raw_fc:
            try:
                field_confidences[key] = float(raw_fc[key])
                continue
            except (TypeError, ValueError):
                pass
        # Cert / barcode style fields from OCR or hint get high confidence
        if key in ("cert_number", "serial_number", "grading_service", "grade") and value:
            field_confidences[key] = max(base_conf, 0.9 if barcode_hint or raw.get(key) else base_conf)
        else:
            field_confidences[key] = base_conf
    candidate["field_confidences"] = field_confidences
    if raw.get("catalog_matcher_version") is not None:
        candidate["catalog_matcher_version"] = raw["catalog_matcher_version"]
    if raw.get("collection_set_key"):
        candidate["collection_set_key"] = raw["collection_set_key"]
    for meta_key in (
        "cert_verified",
        "cert_verification_status",
        "cert_verification_source",
        "cert_verification_url",
        "cert_warnings",
        "cert_discrepancies",
        "verification_url",
        "designation",
        "is_details_grade",
        "population",
        "population_higher",
        "official_images",
    ):
        if raw.get(meta_key) not in (None, "", [], {}):
            candidate[meta_key] = raw[meta_key]
    from apps.catalog.serial_rules import (
        GEIGER_MISSING_SERIAL_WARNING,
        is_geiger_silver_bar,
    )

    if is_geiger_silver_bar(
        title=str(candidate.get("title") or ""),
        mint_or_refiner=str(candidate.get("mint_or_refiner") or ""),
        series=str(candidate.get("series") or ""),
        taxonomy_path=str(candidate.get("taxonomy_path") or ""),
        metal_type=str(candidate.get("metal_type") or ""),
        category=str(candidate.get("category") or ""),
    ) and not str(candidate.get("serial_number") or "").strip():
        auth = dict(candidate.get("authenticity") or {})
        warnings = list(auth.get("warnings") or [])
        if GEIGER_MISSING_SERIAL_WARNING not in warnings:
            warnings.append(GEIGER_MISSING_SERIAL_WARNING)
        auth["warnings"] = warnings
        candidate["authenticity"] = auth
    return candidate


def _enrich_identify_taxonomy(candidate: dict[str, Any], *, grounded: bool) -> dict[str, Any]:
    """Attach suggested taxonomy_path (and optionally grow nodes when grounded)."""
    from apps.catalog.auto_sort import taxonomy_segments_from_candidate
    from apps.catalog.taxonomy import ensure_path, path_join, seed_taxonomy

    try:
        seed_taxonomy()
    except Exception as exc:
        logger.debug("seed_taxonomy skipped: %s", exc)
    segments = list(taxonomy_segments_from_candidate(candidate))
    if not segments:
        candidate.setdefault("taxonomy_path", "")
        candidate.setdefault("taxonomy_path_grounded", False)
        return candidate
    suggested = path_join(*segments)
    node = ensure_path(segments, grounded=bool(grounded))
    if node is not None:
        candidate["taxonomy_path"] = node.path
        candidate["taxonomy_path_grounded"] = True
    else:
        candidate["taxonomy_path"] = suggested
        candidate["taxonomy_path_grounded"] = False
    fc = dict(candidate.get("field_confidences") or {})
    fc["taxonomy_path"] = float(candidate.get("ai_confidence") or 0.0) if grounded else 0.35
    candidate["field_confidences"] = fc
    return candidate


def _sanitize_error_message(message: str) -> str:
    """Redact API keys and bearer tokens before logging or returning error diagnostics."""
    cleaned = re.sub(
        r"([?&](?:key|t|api_key|token)=|key%3D)[^&\s\"']+",
        r"\1***",
        str(message),
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"(Bearer\s+|x-(?:goog-)?api-key['\"]?\s*[:=]\s*['\"]?)[^\s\"',}]+", r"\1***", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(AIza[0-9A-Za-z_-]{10,}|gsk_[0-9A-Za-z_-]{10,}|sk-[0-9A-Za-z_-]{10,})\b", "***", cleaned)
    return cleaned


def _is_retryable_quota_error(exc: Exception) -> bool:
    """Return True if an exception represents an HTTP 429/503 quota or transient rate-limit error."""
    if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in {429, 503}:
        return True
    cause = getattr(exc, "__cause__", None)
    if isinstance(cause, httpx.HTTPStatusError) and cause.response.status_code in {429, 503}:
        return True
    msg = str(exc)
    return "HTTP 429:" in msg or "HTTP 503:" in msg or "429 Too Many Requests" in msg


def _is_retryable_gemini_fallback_error(exc: Exception) -> bool:
    """Return True when Gemini should cascade to its fallback model."""
    if _is_retryable_quota_error(exc):
        return True
    if isinstance(exc, httpx.TimeoutException):
        return True
    cause = getattr(exc, "__cause__", None)
    if isinstance(cause, httpx.TimeoutException):
        return True
    msg = str(exc)
    return (
        "HTTP 400:" in msg
        or "HTTP 404:" in msg
        or "HTTP 502:" in msg
        or "HTTP 504:" in msg
    )


def _get_platform_float(key: str, default: float) -> float:
    from apps.accounts.platform_settings import get_platform_setting

    raw = get_platform_setting(key, str(default)).strip()
    try:
        return float(raw)
    except ValueError:
        return default


def _get_platform_int(key: str, default: int) -> int:
    from apps.accounts.platform_settings import get_platform_setting

    raw = get_platform_setting(key, str(default)).strip()
    try:
        return int(float(raw))
    except ValueError:
        return default


_ALLOWED_IMAGE_MIMES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/heic",
    "image/heif",
}


def _infer_image_mime(img_bytes: bytes, declared_mime: str | None) -> str:
    if img_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if img_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(img_bytes) >= 12 and img_bytes[:4] == b"RIFF" and img_bytes[8:12] == b"WEBP":
        return "image/webp"
    if len(img_bytes) >= 12 and img_bytes[4:8] == b"ftyp":
        brand = img_bytes[8:12]
        if brand in {b"heic", b"heix", b"hevc", b"hevx", b"mif1"}:
            return "image/heic"
        if brand in {b"heif", b"msf1"}:
            return "image/heif"
    mime = (declared_mime or "").strip().lower()
    if mime in _ALLOWED_IMAGE_MIMES:
        return mime
    from ninja.errors import HttpError

    raise HttpError(400, "Unsupported or unrecognized image format.")


def _prepare_images_for_vision(
    images: list[tuple[bytes, str]], max_dimension: int = 1024
) -> list[tuple[bytes, str]]:
    """
    Normalize EXIF orientation, auto-orient sideways notes/slabs upright, apply studio
    shadow-lift enhancement, strip metadata, downscale, and re-encode as JPEG for Vision AI APIs.
    """
    from ninja.errors import HttpError

    from apps.catalog.image_io import safe_open_image, strip_image_metadata
    from apps.catalog.image_processing import _enhance_detail, auto_orient_upright

    prepared: list[tuple[bytes, str]] = []
    for img_bytes, _mime_type in images:
        try:
            img, _ = safe_open_image(img_bytes, draft_max_dimension=max_dimension)
            if max(img.size) > max_dimension:
                img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
            img = auto_orient_upright(_enhance_detail(img))
            if img.mode in {"RGBA", "LA", "P"}:
                rgba = img.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (255, 255, 255))
                bg.paste(rgba, mask=rgba.split()[-1])
                rgb = bg
            else:
                rgb = img if img.mode == "RGB" else img.convert("RGB")
            clean = strip_image_metadata(rgb)
            out = io.BytesIO()
            clean.save(out, format="JPEG", quality=88, optimize=True)
            prepared.append((out.getvalue(), "image/jpeg"))
        except Exception as exc:
            raise HttpError(400, "Invalid or unsupported image file.") from exc
    return prepared


def _extract_gemini_text(data: dict[str, Any]) -> str:
    candidates = data.get("candidates") or []
    if not candidates:
        block_reason = (data.get("promptFeedback") or {}).get("blockReason")
        raise ValueError(f"Gemini returned no candidates (blockReason={block_reason or 'unknown'})")
    parts = ((candidates[0].get("content") or {}).get("parts")) or []
    for part in parts:
        if not part.get("thought") and isinstance(part.get("text"), str) and part["text"].strip():
            return part["text"]
    for part in reversed(parts):
        if isinstance(part.get("text"), str) and part["text"].strip():
            return part["text"]
    finish_reason = candidates[0].get("finishReason")
    raise ValueError(f"Gemini candidate contained no text (finishReason={finish_reason or 'unknown'})")


def _call_gemini_vision_model(
    images: list[tuple[bytes, str]],
    api_key: str,
    prompt: str,
    model_name: str,
    timeout: float = 45.0,
) -> dict[str, Any]:
    from apps.vision.prompt_prefix import split_instruction_prefix

    system_text, user_text = split_instruction_prefix(prompt, IDENTIFICATION_PROMPT)
    parts: list[dict[str, Any]] = [{"text": user_text}]
    for img_bytes, mime_type in images:
        parts.append(
            {
                "inline_data": {
                    "mime_type": mime_type or "image/jpeg",
                    "data": base64.b64encode(img_bytes).decode("ascii"),
                }
            }
        )
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model_name}:generateContent"
    )
    gen_cfg: dict[str, Any] = {
        "responseMimeType": "application/json",
        "temperature": 0.1,
        "maxOutputTokens": 768,
    }
    if "gemini-2.5" in (model_name or "").lower():
        gen_cfg["thinkingConfig"] = {"thinkingBudget": 0}
    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": gen_cfg,
    }
    if system_text:
        payload["systemInstruction"] = {"parts": [{"text": system_text}]}
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(url, json=payload, headers={"x-goog-api-key": api_key})
        try:
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            detail = _sanitize_error_message(exc.response.text[:300])
            raise RuntimeError(f"HTTP {exc.response.status_code}: {detail}") from exc
        data = resp.json()
    text = _extract_gemini_text(data)
    return {"parsed": _extract_json_block(text), "raw": data}


def _call_gemini_vision(
    images: list[tuple[bytes, str]],
    api_key: str,
    prompt: str,
    timeout: float = 45.0,
    models: tuple[str, ...] = GEMINI_VISION_MODELS,
) -> dict[str, Any]:
    """Call Gemini Vision, cascading through fallback models on quota/5xx/timeout errors."""
    if not models:
        raise RuntimeError("No Gemini vision models configured")
    call_deadline = time.monotonic() + max(1.0, float(timeout))
    last_exc: Exception | None = None
    for idx, model_name in enumerate(models):
        remaining_call = call_deadline - time.monotonic()
        if idx > 0 and remaining_call < 3.0:
            break
        is_last = idx >= len(models) - 1
        model_timeout = (
            max(3.0, remaining_call)
            if is_last or len(models) == 1
            else min(15.0, max(3.0, remaining_call))
        )
        try:
            return _call_gemini_vision_model(images, api_key, prompt, model_name, timeout=model_timeout)
        except Exception as exc:
            last_exc = exc
            if _is_retryable_gemini_fallback_error(exc) and not is_last:
                logger.warning(
                    "Gemini model %s failed (%s), cascading to next model",
                    model_name,
                    _sanitize_error_message(str(exc)),
                )
                continue
            raise
    if last_exc is not None:
        raise last_exc
    raise RuntimeError("No Gemini vision models configured")  # pragma: no cover


def _extract_openai_compat_text(raw_content: Any) -> str:
    if isinstance(raw_content, list):
        parts: list[str] = []
        for item in raw_content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("type") in (None, "text", "output_text"):
                parts.append(str(item.get("text") or ""))
        return "".join(parts)
    return str(raw_content or "")


def _call_openai_compat_chat(
    endpoint: str,
    api_key: str,
    model_name: str,
    prompt: str,
    images: list[tuple[bytes, str]] | None = None,
    extra_headers: dict[str, str] | None = None,
    timeout: float = 45.0,
) -> dict[str, Any]:
    """Call an OpenAI-compatible chat/completions endpoint (Groq or OpenRouter) for vision or text."""
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    if extra_headers:
        headers.update(extra_headers)

    from apps.vision.prompt_prefix import split_instruction_prefix

    system_text, user_text = split_instruction_prefix(prompt, IDENTIFICATION_PROMPT)
    if not user_text:
        user_text = prompt
    if images:
        content: Any = [{"type": "text", "text": user_text}]
        for img_bytes, mime_type in images:
            b64 = base64.b64encode(img_bytes).decode("ascii")
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime_type or 'image/jpeg'};base64,{b64}"},
                }
            )
    else:
        content = user_text
    model_lower = (model_name or "").lower()
    messages: list[dict[str, Any]] = []
    if system_text:
        system_content: Any = system_text
        if "openrouter.ai" in endpoint and ("anthropic" in model_lower or "claude" in model_lower):
            system_content = [
                {"type": "text", "text": system_text, "cache_control": {"type": "ephemeral"}}
            ]
        messages.append({"role": "system", "content": system_content})
    messages.append({"role": "user", "content": content})

    payload: dict[str, Any] = {
        "model": model_name,
        "messages": messages,
        "temperature": 0.1,
        "max_tokens": OPENAI_COMPAT_MAX_TOKENS,
        "response_format": {"type": "json_object"},
    }
    if "api.groq.com" in endpoint:
        if model_lower.startswith("qwen/"):
            payload["reasoning_effort"] = "none"
        elif model_lower.startswith("openai/gpt-oss"):
            payload["reasoning_effort"] = "low"
    elif "openrouter.ai" in endpoint:
        payload["reasoning"] = {"effort": "none"}
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(endpoint, headers=headers, json=payload)
        for _ in range(2):
            if resp.status_code != 400:
                break
            body_lower = resp.text.lower()
            removed = False
            if "response_format" in payload and "response_format" in body_lower:
                payload.pop("response_format", None)
                removed = True
            if "reasoning_effort" in payload and (
                "reasoning_effort" in body_lower or "reasoning" in body_lower
            ):
                payload.pop("reasoning_effort", None)
                removed = True
            if "reasoning" in payload and "reasoning" in body_lower:
                payload.pop("reasoning", None)
                removed = True
            if not removed:
                break
            resp = client.post(endpoint, headers=headers, json=payload)
        try:
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            detail = _sanitize_error_message(exc.response.text[:300])
            raise RuntimeError(f"HTTP {exc.response.status_code}: {detail}") from exc
        data = resp.json()
    from apps.vision.prompt_prefix import log_prompt_cache_usage

    log_prompt_cache_usage(model_name, data.get("usage") if isinstance(data, dict) else None)
    raw_content = (data.get("choices") or [{}])[0].get("message", {}).get("content")
    text = _extract_openai_compat_text(raw_content)
    if not text.strip():
        raise ValueError("Provider returned empty completion text")
    return {"parsed": _extract_json_block(text), "raw": data}


def _call_anthropic_messages(
    api_key: str,
    model_name: str,
    prompt: str,
    images: list[tuple[bytes, str]] | None = None,
    max_tokens: int = 1024,
    timeout: float = 25.0,
) -> dict[str, Any]:
    """Call Anthropic's Messages API for multimodal (base64 image blocks) or text-only structuring."""
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    from apps.vision.prompt_prefix import anthropic_system_blocks, split_instruction_prefix

    system_text, user_text = split_instruction_prefix(prompt, IDENTIFICATION_PROMPT)
    if not system_text:
        system_text = ""
        user_text = prompt
    content: list[dict[str, Any]] = []
    for img_bytes, mime_type in images or []:
        content.append(
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": mime_type or "image/jpeg",
                    "data": base64.b64encode(img_bytes).decode("ascii"),
                },
            }
        )
    content.append({"type": "text", "text": user_text})

    def _payload(*, cache: bool) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": model_name,
            "max_tokens": max_tokens,
            "temperature": 0.1,
            "messages": [{"role": "user", "content": content}],
        }
        if system_text:
            body["system"] = anthropic_system_blocks(system_text, cache=cache)
        return body

    payload = _payload(cache=bool(system_text))
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(ANTHROPIC_MESSAGES_URL, headers=headers, json=payload)
        if resp.status_code == 400 and "cache_control" in resp.text:
            payload = _payload(cache=False)
            resp = client.post(ANTHROPIC_MESSAGES_URL, headers=headers, json=payload)
        try:
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            detail = _sanitize_error_message(exc.response.text[:300])
            raise RuntimeError(f"HTTP {exc.response.status_code}: {detail}") from exc
        data = resp.json()
    from apps.vision.prompt_prefix import log_prompt_cache_usage

    log_prompt_cache_usage(model_name, data.get("usage") if isinstance(data, dict) else None)
    text = "".join(
        str(block.get("text") or "")
        for block in (data.get("content") or [])
        if block.get("type") == "text"
    )
    if not text.strip():
        raise ValueError("Anthropic returned empty completion text")
    return {"parsed": _extract_json_block(text), "raw": data}


_GEMINI_COOLDOWN_SECONDS = 120


def _gemini_cooldown_key(workspace: Workspace) -> str:
    return f"vision:gemini_quota_cooldown:{workspace.id}"


def _is_gemini_in_cooldown(workspace: Workspace) -> bool:
    return bool(cache.get(_gemini_cooldown_key(workspace)))


def _mark_gemini_cooldown(workspace: Workspace, ttl: int = _GEMINI_COOLDOWN_SECONDS) -> None:
    cache.set(_gemini_cooldown_key(workspace), True, timeout=ttl)


_PROVIDER_COOLDOWN_SECONDS = 120


def _provider_cooldown_key(provider: str, workspace: Workspace) -> str:
    return f"vision:{provider}_quota_cooldown:{workspace.id}"


def _is_provider_in_cooldown(provider: str, workspace: Workspace) -> bool:
    """Per-workspace 429 cooldown for BYOK providers (e.g. ``openai``, ``claude``)."""
    return bool(cache.get(_provider_cooldown_key(provider, workspace)))


def _mark_provider_cooldown(provider: str, workspace: Workspace, ttl: int = _PROVIDER_COOLDOWN_SECONDS) -> None:
    cache.set(_provider_cooldown_key(provider, workspace), True, timeout=ttl)


def _is_quota_error(msg: str) -> bool:
    """Return True when an upstream provider error indicates HTTP 429 or quota exhaustion."""
    lower = (msg or "").lower()
    return "429" in lower or "quota" in lower or "rate limit" in lower or "too many requests" in lower


def _parse_ollama_response(raw_body: str) -> tuple[str, Any]:
    """Parse an Ollama /api/chat response from either JSON or NDJSON chunks."""
    stripped = (raw_body or "").strip()
    if not stripped:
        raise ValueError("Ollama returned empty response body")

    try:
        data = json.loads(stripped)
        if isinstance(data, dict):
            msg = data.get("message") or {}
            text = msg.get("content") or data.get("response") or msg.get("thinking") or ""
            if not str(text).strip():
                raise ValueError("Ollama returned empty completion text")
            return str(text), data
    except json.JSONDecodeError:
        pass

    chunks: list[dict[str, Any]] = []
    parts: list[str] = []
    thinking_parts: list[str] = []
    for line in stripped.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            chunks = []
            break
        if isinstance(obj, dict):
            chunks.append(obj)
            msg = obj.get("message") or {}
            chunk_text = msg.get("content") or obj.get("response") or ""
            if chunk_text:
                parts.append(str(chunk_text))
            elif msg.get("thinking"):
                thinking_parts.append(str(msg["thinking"]))

    if chunks:
        joined = "".join(parts) or "".join(thinking_parts)
        if not joined.strip():
            raise ValueError("Ollama returned empty completion text")
        return joined, {"chunks": chunks}

    raise ValueError("Ollama returned non-JSON response")


_MAX_OLLAMA_RESPONSE_BYTES = 2 * 1024 * 1024


def _post_ollama_chat(
    ollama_url: str,
    model_name: str,
    messages: list[dict[str, Any]],
    timeout: float = 45.0,
) -> tuple[dict[str, Any], Any]:
    """Call Ollama /api/chat with thinking disabled, SSRF pinning, and 2 MB response cap."""
    from django.conf import settings as django_settings

    from config.safe_http import create_safe_httpx_client, read_bounded_response

    safe_base = validate_ollama_url(ollama_url)
    endpoint = f"{safe_base}/api/chat"
    payload: dict[str, Any] = {
        "model": model_name,
        "stream": False,
        "think": False,
        "format": "json",
        "options": {"temperature": 0.1, "num_predict": 450},
        "messages": messages,
    }
    allowed_hosts = {
        h.strip().lower().rstrip(".")
        for h in getattr(django_settings, "OLLAMA_ALLOWED_HOSTS", [])
        if h.strip()
    }
    allowed_ports = set(getattr(django_settings, "OLLAMA_ALLOWED_PORTS", {80, 443, 11434}))
    try:
        with create_safe_httpx_client(
            timeout=timeout,
            allowed_hosts=allowed_hosts,
            allowed_ports=allowed_ports,
        ) as client:
            resp = client.post(endpoint, json=payload)
            if resp.status_code == 400 and "think" in resp.text.lower():
                payload.pop("think", None)
                resp = client.post(endpoint, json=payload)
            try:
                resp.raise_for_status()
            except httpx.HTTPStatusError as exc:
                raise RuntimeError(f"HTTP {exc.response.status_code}: Ollama request failed") from exc
            raw_bytes = read_bounded_response(resp, _MAX_OLLAMA_RESPONSE_BYTES)
    except RuntimeError:
        raise
    except (httpx.HTTPError, ValueError) as exc:
        raise RuntimeError("Ollama provider unavailable") from exc
    raw_body = raw_bytes.decode("utf-8", errors="replace")
    text, data = _parse_ollama_response(raw_body)
    return _extract_json_block(text), data


def _call_ollama_vision(
    images: list[tuple[bytes, str]],
    ollama_url: str,
    model_name: str,
    prompt: str,
    timeout: float = 45.0,
) -> dict[str, Any]:
    message: dict[str, Any] = {"role": "user", "content": prompt}
    if images:
        message["images"] = [base64.b64encode(b).decode("ascii") for b, _ in images]
    parsed, data = _post_ollama_chat(
        ollama_url,
        model_name or "llama3.2-vision",
        [message],
        timeout=timeout,
    )
    return {"parsed": parsed, "raw": data}


def _run_image_verification(
    images: list[tuple[bytes, str]],
    parsed: dict[str, Any] | None,
    intake_mode: str,
    *,
    precomputed_quality: list[dict[str, Any]] | None = None,
) -> tuple[str, list[str]]:
    from apps.catalog.image_processing import analyze_image_quality_and_forensics

    use_precomputed = (
        precomputed_quality is not None and len(precomputed_quality) == len(images)
    )
    warnings: list[str] = []
    for idx, (img_bytes, _) in enumerate(images):
        res = (
            precomputed_quality[idx]
            if use_precomputed and precomputed_quality is not None
            else analyze_image_quality_and_forensics(img_bytes, mode=intake_mode)
        )
        for w in res["warnings"]:
            prefix = f"Photo {idx + 1}: " if len(images) > 1 else ""
            warnings.append(f"{prefix}{w}")

    auth = (parsed or {}).get("authenticity") or {}
    if isinstance(auth, dict):
        if auth.get("is_pic_of_pic") or auth.get("is_physical_item") is False:
            warnings.append("AI detected a possible photo of a screen/print rather than a physical item.")
        if auth.get("is_synthetic_or_edited"):
            warnings.append("AI detected signs of heavy editing or synthetic generation.")
        if len(images) >= 2 and auth.get("front_back_consistent") is False:
            warnings.append("Front and back images may not belong to the same coin or note.")
        for w in auth.get("warnings") or []:
            ws = str(w).strip()
            if ws and ws not in warnings:
                warnings.append(ws)

    status = "FLAGGED" if warnings else "VERIFIED"
    return status, warnings


def _enrich_candidate_from_catalog(
    candidate: dict[str, Any], workspace: Workspace
) -> dict[str, Any]:
    """Enrich an OCR-derived candidate using PCGS cert or Numista catalog APIs when configured."""
    from apps.valuation.providers import lookup_numista_specs, lookup_pcgs_cert

    pcgs_token = _get_secret(workspace, ProviderCredential.Provider.PCGS)
    if (
        not candidate.get("cert_verified")
        and candidate.get("grading_service") == "PCGS"
        and candidate.get("cert_number")
        and pcgs_token
    ):
        pcgs_res = lookup_pcgs_cert(candidate["cert_number"], pcgs_token, workspace=workspace)
        if pcgs_res and pcgs_res.get("market_value") and not candidate.get("estimated_value_usd"):
            candidate["estimated_value_usd"] = float(pcgs_res["market_value"])

    numista_key = _get_secret(workspace, ProviderCredential.Provider.NUMISTA_KEY)
    if candidate.get("title") and numista_key:
        numista_res = lookup_numista_specs(
            candidate["title"],
            year=str(candidate.get("year") or ""),
            country=str(candidate.get("country") or ""),
            denomination=str(candidate.get("denomination") or ""),
            api_key=numista_key,
            workspace=workspace,
        )
        if numista_res:
            specs = numista_res.get("specs") or {}
            if specs.get("gross_weight_grams") and not candidate.get("weight_value"):
                candidate["weight_value"] = float(specs["gross_weight_grams"])
                candidate["weight_unit"] = "G"
    if candidate.get("cert_verified"):
        return candidate
    from apps.catalog.fractional_metal import normalize_fractional_metal_candidate
    from apps.catalog.goldback import normalize_goldback_candidate
    from apps.catalog.silverback import normalize_silverback_candidate
    from apps.catalog.spot_checks import attach_spot_checks_to_candidate
    from apps.catalog.us_circulating import normalize_us_circulating_candidate

    normalized = normalize_fractional_metal_candidate(
        normalize_us_circulating_candidate(
            normalize_silverback_candidate(normalize_goldback_candidate(candidate))
        )
    )
    return attach_spot_checks_to_candidate(normalized)


_BULLION_METALS = frozenset({"SILVER", "GOLD", "PLATINUM", "PALLADIUM"})
_METAL_OCR_RE = re.compile(
    r"\b(SILVER|GOLD|PLATINUM|PALLADIUM|FINE|MEDAL|BULLION|TROY|\.999|999\+|OZ|OUNCE)\b",
    re.I,
)
_COIN_DENOM_OCR_RE = re.compile(
    r"\b(ONE\s+CENT|CENTS?|PENNY|DIME|NICKEL|QUARTER|DOLLAR|HALF|PFENNIG|EURO|PENCE)\b",
    re.I,
)
_EMPTY_DENOM = frozenset({"", "NOT APPLICABLE", "N/A", "NONE", "NA"})
_GENERIC_PLACEHOLDER_TITLE_RE = re.compile(
    r"^(?:(?:NGC|PCGS|PCGS\s+BANKNOTE|ANACS|ICG|SEGS|CACG|CAC|PMG|PSA|BGS|CGC|SGC|TAG)\s*)?"
    r"(?:(?:MS|PR|PF|AU|XF|EF|VF|VG|AG|FR|PO)\s*-?\s*\d{1,2}\s*)?"
    r"(?:COIN|SLAB|NOTE|BANKNOTE|CARD|ITEM|UNKNOWN)$",
    re.I,
)


_VALID_SLAB_GRADE_RE = re.compile(
    r"^(?:"
    r"(?:CAC\s+)?(?:MS|PR|PF|SP|AU|XF|EF|VF|VG|F|G|AG|FR|PO)\s*-?\s*(?:[1-9]|[1-6]\d|70)(?:\s*(?:ULTRA\s*CAMEO|DEEP\s*CAMEO|CAMEO|UCAM|DCAM|CAM|UC|DMPL|PL|FB|FH|FSB|FT|FS|FBL|RD|RB|BN|RDV|DETAILS|EPQ|PPQ|\+|★))*"
    r"|(?:UNC|AU|XF|EF|VF|VG|F|G|AG|FR|PO)\s+DETAILS\b.*"
    r"|(?:[1-6]\d|70)\s*(?:EPQ|PPQ)\b.*"
    r"|(?:GEM\s*MT|GEM\s*MINT|PRISTINE|MINT|NM-MT|NM|EX-MT|EX|VG-EX|VG|GOOD|PR)\s*(?:10|9\.5|9|8\.5|8|7\.5|7|6\.5|6|5|4|3|2|1)(?:\.\d)?"
    r"|(?:10|9\.5|9|8\.5|8|7\.5|7|6\.5|6|5|4|3|2|1)"
    r"|GENUINE\b.*|DETAILS\b.*|BU|BRILLIANT\s+UNCIRCULATED|GEM\s+UNCIRCULATED|GEM\s+PROOF|UNC|PROOF"
    r")$",
    re.I,
)
_SLAB_GRADE_IN_OCR_RE = re.compile(
    r"\b(?:MS|PR|PF|SP|AU|XF|EF|VF|VG|F|G|AG|FR|PO)\s*-?\s*(?:[1-9]|[1-6]\d|70)\b|\b(?:GEM\s*MT|GENUINE|BRILLIANT\s+UNCIRCULATED|GEM\s+UNCIRCULATED|GEM\s+PROOF)\b",
    re.I,
)
_SLAB_YEAR_RE = re.compile(r"\b(?:1[5-9]\d{2}|20[0-3]\d)\b")
_DATELESS_SLAB_RE = re.compile(
    r"\b(?:TOKEN|MEDAL|PRIVATE\s+ISSUE|UNDATED|ANCIENT|CARD)\b",
    re.I,
)


def _is_valid_slab_grade(grade: str) -> bool:
    """Return True when ``grade`` matches a known coin, paper, or card slab grade."""
    g = re.sub(r"\s+", " ", (grade or "").strip())
    if not g:
        return False
    return bool(_VALID_SLAB_GRADE_RE.fullmatch(g))


def _slab_needs_year(candidate: dict[str, Any]) -> bool:
    """Return True when a slab candidate is missing a year and does not look dateless."""
    if str(candidate.get("year") or "").strip():
        return False
    cat = str(candidate.get("category") or "").strip().upper()
    if cat == "CARD":
        return False
    title = str(candidate.get("title") or "")
    if _SLAB_YEAR_RE.search(title):
        return False
    blob = f"{title} {candidate.get('notes') or ''}"
    if _DATELESS_SLAB_RE.search(blob):
        return False
    return True


def _ocr_text_candidate_is_grounded(
    ocr_text: str,
    hints: dict[str, Any] | None,
    candidate: dict[str, Any] | None,
) -> bool:
    """
    Return True when an OCR_TEXT candidate's critical claims are supported by OCR/hints.
    Blocks motto-only hallucinations (e.g. Lincoln cent → American Liberty silver medal)
    and incomplete/invalid-cert slabs (e.g. NGC Gen 6+ reverse hologram serials).
    """
    from .barcode_parser import is_valid_cert_number_for_service

    hints = hints or {}
    cand = candidate or {}
    text = (ocr_text or "").upper()
    title = str(cand.get("title") or "").upper()
    category = str(cand.get("category") or hints.get("category") or "").upper()
    metal = str(cand.get("metal_type") or hints.get("metal_type") or "NONE").upper()
    denom = str(cand.get("denomination") or hints.get("denomination") or "").upper().strip()

    if not title.strip() or _GENERIC_PLACEHOLDER_TITLE_RE.fullmatch(title.strip()):
        return False

    try:
        conf = float(cand.get("ai_confidence") or 0.0)
    except (TypeError, ValueError):
        conf = 0.0
    if 0.0 < conf < 0.75:
        return False

    svc = str(cand.get("grading_service") or hints.get("grading_service") or "NONE").strip().upper()
    cert = str(cand.get("cert_number") or "").strip()
    grade = str(cand.get("grade") or "").strip()

    if cert and svc not in ("", "NONE") and not is_valid_cert_number_for_service(svc, cert):
        return False

    if hints.get("looks_like_slab") or category == "SLAB":
        if not svc or svc == "NONE":
            return False
        if not cert or not is_valid_cert_number_for_service(svc, cert):
            return False
        if not grade or not _is_valid_slab_grade(grade):
            if hints.get("looks_like_slab") or not _SLAB_GRADE_IN_OCR_RE.search(text):
                return False
        if _slab_needs_year(cand):
            return False

    from apps.catalog.reference_catalog import _candidate_contradicts_ocr

    if _candidate_contradicts_ocr(
        text,
        hints,
        title=str(cand.get("title") or ""),
        series=str(cand.get("series") or ""),
        country=str(cand.get("country") or ""),
        denomination=str(cand.get("denomination") or ""),
        metal_type=str(cand.get("metal_type") or "NONE"),
        weight_value=cand.get("weight_value"),
        allow_unspecified_metal=True,
    ):
        return False

    # Strong slab / card evidence may short-circuit without Vision.
    if hints.get("grading_service") not in (None, "", "NONE") and hints.get("cert_number"):
        return True
    if category == "CARD" or hints.get("card_game") or hints.get("card_number"):
        if cand.get("card_number") or cand.get("set_name") or cand.get("card_game") or hints.get("card_game"):
            return True

    try:
        purity = float(cand.get("purity") or 0)
    except (TypeError, ValueError):
        purity = 0.0
    try:
        weight_value = float(cand.get("weight_value") or 0)
    except (TypeError, ValueError):
        weight_value = 0.0

    claims_precious = (
        metal in _BULLION_METALS
        or (
            purity >= 0.9
            and weight_value >= 0.5
            and metal not in ("NONE", "COPPER", "NICKEL", "ZINC", "CLAD", "")
        )
        or "MEDAL" in title
        or "SILVER" in title
        or "GOLD" in title
        or "PLATINUM" in title
    )
    if claims_precious and not _METAL_OCR_RE.search(text):
        return False

    # Motto-only OCR (year + LIBERTY/UNITED/PLURIBUS) without denomination/metal is not enough
    # to finalize a coin/bullion identity via text-only LLM.
    motto_rich = bool(
        re.search(r"\b(19|20)\d{2}\b", text)
        and re.search(r"\b(LIBERTY|PLURIBUS|UNITED\s+STATES|IN\s+GOD\s+WE\s+TRUST)\b", text)
    )
    if motto_rich and not _COIN_DENOM_OCR_RE.search(text) and not _METAL_OCR_RE.search(text):
        return False

    if category in ("CARD", "PAPER"):
        return True

    if _COIN_DENOM_OCR_RE.search(text):
        return True

    if denom and denom not in _EMPTY_DENOM:
        denom_token = re.sub(r"[^A-Z0-9]", "", denom)
        text_compact = re.sub(r"[^A-Z0-9]", "", text)
        if denom_token and denom_token in text_compact:
            return True
        if any(tok and tok in text for tok in denom.replace("$", "").split() if len(tok) > 1):
            return True
        return False

    if claims_precious:
        return bool(_METAL_OCR_RE.search(text))

    # Titled coin/bullion without denom or metal support in OCR
    if title and not hints.get("denomination") and not hints.get("series") and not _METAL_OCR_RE.search(text):
        return False

    return True


def _cached_ocr_text_hit_is_safe(provider_used: str | None, candidate: dict[str, Any] | None) -> bool:
    """Reject poisoned OCR_TEXT or pre-v2 LOCAL_CATALOG/COLLECTION_LEARNING cache entries."""
    prov = (provider_used or "").upper()
    cand = candidate or {}
    if prov in ("LOCAL_CATALOG", "COLLECTION_LEARNING"):
        from apps.catalog.reference_catalog import CATALOG_MATCHER_VERSION

        try:
            return int(cand.get("catalog_matcher_version") or 0) >= CATALOG_MATCHER_VERSION
        except (TypeError, ValueError):
            return False
    if str(cand.get("title") or "").strip().lower() == "2026 emerging liberty dime":
        from apps.catalog.us_circulating import is_emerging_liberty_dime

        svc = str(cand.get("grading_service") or "NONE").strip().upper()
        notes_s = str(cand.get("notes") or "")
        if (svc not in ("", "NONE") and str(cand.get("category") or "").upper() != "SLAB") or (
            notes_s and not is_emerging_liberty_dime(notes_s)
        ):
            return False
    if prov != "OCR_TEXT":
        return True
    title = str(cand.get("title") or "").upper()
    if not title.strip() or _GENERIC_PLACEHOLDER_TITLE_RE.fullmatch(title.strip()):
        return False
    try:
        conf = float(cand.get("ai_confidence") or 0.0)
    except (TypeError, ValueError):
        conf = 0.0
    if 0.0 < conf < 0.70:
        return False
    svc = str(cand.get("grading_service") or "NONE").strip().upper()
    cat_u = str(cand.get("category") or "").strip().upper()
    if cat_u == "SLAB" or svc not in ("", "NONE"):
        from .barcode_parser import is_valid_cert_number_for_service

        cert = str(cand.get("cert_number") or "").strip()
        grade = str(cand.get("grade") or "").strip()
        if not cert or not is_valid_cert_number_for_service(svc, cert):
            return False
        if not grade or not _is_valid_slab_grade(grade):
            return False
        if _slab_needs_year(cand):
            return False
    metal = str(cand.get("metal_type") or "NONE").upper()
    denom = str(cand.get("denomination") or "").upper().strip()
    if denom not in _EMPTY_DENOM:
        return True
    # Production poison (job 000e1970) stored metal=NONE with a silver-medal title.
    if "MEDAL" in title:
        return False
    if any(tok in title for tok in ("SILVER", "GOLD", "PLATINUM", "PALLADIUM")) and "CERTIFICATE" not in title:
        return False
    if metal in _BULLION_METALS and any(tok in title for tok in ("LIBERTY", "MEDAL", "SILVER", "GOLD")):
        return False
    return True


_DEFAULT_EXTRACT_BARCODE_HINT = extract_barcode_hint
_DEFAULT_EXTRACT_BARCODE_PAYLOADS = extract_barcode_payloads
_DEFAULT_RUN_IMAGE_VERIFICATION = _run_image_verification


def _invoke_image_verification(
    images: list[tuple[bytes, str]],
    parsed: dict[str, Any] | None,
    intake_mode: str,
    precomputed_quality: list[dict[str, Any]] | None = None,
) -> tuple[str, list[str]]:
    if (
        precomputed_quality is not None
        and _run_image_verification is _DEFAULT_RUN_IMAGE_VERIFICATION
    ):
        return _run_image_verification(
            images,
            parsed,
            intake_mode,
            precomputed_quality=precomputed_quality,
        )
    return _run_image_verification(images, parsed, intake_mode)


def _attempt_ocr_fallback(
    *,
    workspace: Workspace,
    images: list[tuple[bytes, str]],
    vision_images: list[tuple[bytes, str]],
    barcode_hint: str | None,
    intake_mode: str,
    gemini_key: str,
    groq_key: str,
    openrouter_key: str,
    ollama_url: str,
    ollama_model: str,
    provider_errors: list[str],
    skip_ollama_text: bool = False,
    skip_gemini: bool = False,
    deadline: float | None = None,
    precomputed_ocr_text: str | None = None,
    precomputed_hints: dict[str, Any] | None = None,
    openai_key: str = "",
    anthropic_key: str = "",
    require_text_llm: bool = False,
    skip_text_llm: bool = False,
    precomputed_candidates: list[dict[str, Any]] | None = None,
    text_llm_budget_seconds: float | None = None,
    precomputed_quality: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Run local OCR, optional text-only LLM structuring, and deterministic catalog enrichment."""
    if precomputed_ocr_text is None and deadline is not None and deadline - time.monotonic() < 12.0:
        return None
    ocr_text = precomputed_ocr_text if precomputed_ocr_text is not None else extract_text_from_images(vision_images)
    if not ocr_text.strip():
        return None
    hints = precomputed_hints if precomputed_hints is not None else parse_ocr_numismatic_hints(ocr_text, barcode_hint=barcode_hint)
    if not hints.get("has_usable_hints"):
        return None

    from apps.vision.grounding import format_candidates_context, retrieve_corpus_candidates

    ocr_candidates = (
        precomputed_candidates
        if precomputed_candidates is not None
        else retrieve_corpus_candidates(ocr_text=ocr_text, hints=hints)
    )
    ocr_cand_block = format_candidates_context(ocr_candidates)
    ocr_prompt = (
        f"{IDENTIFICATION_PROMPT}\n"
        "No image is attached. Parse the following OCR-extracted text from the item into the JSON schema above.\n"
        f"{ocr_cand_block}"
        f"OCR Text:\n{ocr_text}\n"
    )
    if barcode_hint:
        ocr_prompt += f"Detected slab barcode/QR hint: {barcode_hint}\n"

    parsed_res: dict[str, Any] | None = None
    provider_used = "OCR_CATALOG"

    if text_llm_budget_seconds is not None:
        now_mono = time.monotonic()
        llm_deadline = (
            min(deadline, now_mono + max(1.0, text_llm_budget_seconds))
            if deadline is not None
            else now_mono + max(1.0, text_llm_budget_seconds)
        )
    else:
        llm_deadline = deadline

    def _text_timeout() -> float:
        if llm_deadline is None:
            return 10.0
        cap = 5.0 if text_llm_budget_seconds is not None else 10.0
        return min(cap, max(2.0, llm_deadline - time.monotonic()))

    # Try text-only LLM structuring (zero image tokens)
    effective_skip_text_llm = skip_text_llm or (
        deadline is not None and deadline - time.monotonic() < 5.0
    )
    text_attempts: list[tuple[str, str, Any]] = []
    if not effective_skip_text_llm:
        if groq_key and not _is_provider_in_cooldown("groq", workspace):
            text_attempts.append(
                (
                    "Groq-Text",
                    "groq",
                    lambda: _call_openai_compat_chat(
                        GROQ_CHAT_URL,
                        groq_key,
                        GROQ_TEXT_MODEL,
                        ocr_prompt,
                        images=None,
                        timeout=_text_timeout(),
                    ),
                )
            )
        if openrouter_key and not _is_provider_in_cooldown("openrouter", workspace):
            text_attempts.append(
                (
                    "OpenRouter-Text",
                    "openrouter",
                    lambda: _call_openai_compat_chat(
                        OPENROUTER_CHAT_URL,
                        openrouter_key,
                        OPENROUTER_TEXT_MODEL,
                        ocr_prompt,
                        images=None,
                        extra_headers={
                            "HTTP-Referer": "https://stackerstash.com",
                            "X-Title": "Stacker Stash",
                        },
                        timeout=_text_timeout(),
                    ),
                )
            )
        if gemini_key and not skip_gemini:
            text_attempts.append(
                (
                    "Gemini-Text",
                    "gemini",
                    lambda: _call_gemini_vision_model(
                        [], gemini_key, ocr_prompt, "gemini-2.5-flash-lite", timeout=_text_timeout()
                    ),
                )
            )
        if openai_key and not _is_provider_in_cooldown("openai", workspace):
            text_attempts.append(
                (
                    "OpenAI-Text",
                    "openai",
                    lambda: _call_openai_compat_chat(
                        OPENAI_CHAT_URL,
                        openai_key,
                        OPENAI_TEXT_MODEL,
                        ocr_prompt,
                        images=None,
                        timeout=_text_timeout(),
                    ),
                )
            )
        if anthropic_key and not _is_provider_in_cooldown("claude", workspace):
            text_attempts.append(
                (
                    "Claude-Text",
                    "claude",
                    lambda: _call_anthropic_messages(
                        anthropic_key,
                        ANTHROPIC_TEXT_MODEL,
                        ocr_prompt,
                        images=None,
                        timeout=_text_timeout(),
                    ),
                )
            )
        if ollama_url and not skip_ollama_text:
            ollama_ocr_prompt = _build_ollama_prompt(ocr_prompt)
            text_attempts.append(
                (
                    "Ollama-Text",
                    "ollama",
                    lambda: _call_ollama_vision(
                        [], ollama_url, ollama_model, ollama_ocr_prompt, timeout=_text_timeout()
                    ),
                )
            )

    if require_text_llm and not text_attempts:
        return None

    min_remaining = 1.5 if text_llm_budget_seconds is not None else 5.0
    for label, cooldown_provider, fn in text_attempts:
        if llm_deadline is not None and llm_deadline - time.monotonic() < min_remaining:
            break
        try:
            parsed_res = fn()
            provider_used = "OCR_TEXT"
            break
        except Exception as exc:
            sanitized = _sanitize_error_message(str(exc))
            if _is_quota_error(sanitized):
                if cooldown_provider == "gemini":
                    _mark_gemini_cooldown(workspace)
                elif cooldown_provider in {"groq", "openrouter", "openai", "claude"}:
                    _mark_provider_cooldown(cooldown_provider, workspace)
            logger.debug("OCR text-only LLM (%s) failed: %s", label, sanitized)

    if require_text_llm and parsed_res is None:
        return None

    raw_parsed = parsed_res["parsed"] if parsed_res else hints
    candidate = _normalize_candidate(raw_parsed, barcode_hint, ocr_text=ocr_text)
    candidate = _enrich_candidate_from_catalog(candidate, workspace)

    job = IdentificationJob.objects.create(
        workspace=workspace,
        status=IdentificationJob.Status.SUCCEEDED,
        provider_used=provider_used,
        parsed_candidate=candidate,
        raw_response=(parsed_res.get("raw") if parsed_res else {"ocr_text": ocr_text}) or {},
    )
    verification_status, verification_warnings = _invoke_image_verification(
        images, raw_parsed, intake_mode, precomputed_quality=precomputed_quality
    )
    warning = _sanitize_identify_user_warning(
        f"Vision AI unavailable; pre-filled using local OCR fallback ({provider_used}).",
        provider_errors,
    )
    return {
        "job_id": str(job.id),
        "provider_used": provider_used,
        "candidate": candidate,
        "warning": warning,
        "provider_errors": provider_errors,
        "verification_status": verification_status,
        "verification_warnings": verification_warnings,
        "quota_deferred": any(_is_quota_error(e) for e in provider_errors),
    }


def _merge_ocr_hints_into_parsed(
    parsed: dict[str, Any], ocr_hints: dict[str, Any]
) -> dict[str, Any]:
    """Fill missing fields in a vision provider's parsed dict using local OCR hints."""
    merged = dict(parsed)
    for field in (
        "year",
        "serial_number",
        "denomination",
        "country",
        "series",
        "mint_or_refiner",
        "mint_mark",
        "cert_number",
        "grade",
        "slab_designation",
        "variety",
        "error_type",
        "friedberg_number",
        "pick_number",
        "card_number",
        "set_code",
        "card_edition",
        "rarity",
    ):
        if not str(merged.get(field) or "").strip() and str(ocr_hints.get(field) or "").strip():
            merged[field] = ocr_hints[field]
    for enum_field in ("grading_service", "metal_type", "strike_designation", "color_designation", "details_reason", "cac_sticker"):
        if (not merged.get(enum_field) or merged.get(enum_field) == "NONE") and (
            ocr_hints.get(enum_field) and ocr_hints.get(enum_field) != "NONE"
        ):
            merged[enum_field] = ocr_hints[enum_field]
    if not merged.get("is_details_grade") and ocr_hints.get("is_details_grade"):
        merged["is_details_grade"] = True
    if not merged.get("surface_problems") and ocr_hints.get("surface_problems"):
        merged["surface_problems"] = list(ocr_hints["surface_problems"])
    if not merged.get("slab_stickers") and ocr_hints.get("slab_stickers"):
        merged["slab_stickers"] = list(ocr_hints["slab_stickers"])
    if not merged.get("mintage") and ocr_hints.get("mintage"):
        merged["mintage"] = ocr_hints["mintage"]
    if not merged.get("weight_value") and ocr_hints.get("weight_value"):
        merged["weight_value"] = ocr_hints["weight_value"]
        if not merged.get("weight_unit") and ocr_hints.get("weight_unit"):
            merged["weight_unit"] = ocr_hints["weight_unit"]
    return merged


def _crop_2x2_flip_coin_window_for_vision(im: Image.Image) -> Image.Image:
    """
    When a roughly-square 2x2 flip image has a centered circular coin occupying <55%
    of the frame width, crop tightly to the coin window for Vision AI legibility.
    Full-frame OCR still runs separately on the uncropped image to preserve flip notes.
    """
    try:
        import cv2
        import numpy as np

        w, h = im.size
        if w < 120 or h < 120:
            return im
        aspect = w / float(h)
        if not (0.78 <= aspect <= 1.28):
            return im
        if im.mode in {"RGBA", "LA", "P"}:
            rgba = im.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.split()[-1])
            rgb = bg
        else:
            rgb = im.convert("RGB")
        arr = np.asarray(rgb)
        scale = 320.0 / float(max(w, h))
        sw, sh = max(32, int(round(w * scale))), max(32, int(round(h * scale)))
        small = cv2.resize(arr, (sw, sh), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)
        blurred = cv2.GaussianBlur(gray, (5, 5), 1.2)
        min_dim = min(sw, sh)
        circles = cv2.HoughCircles(
            blurred,
            cv2.HOUGH_GRADIENT,
            dp=1.2,
            minDist=min_dim * 0.15,
            param1=85,
            param2=24,
            minRadius=max(8, int(min_dim * 0.06)),
            maxRadius=max(16, int(min_dim * 0.275)),
        )
        if circles is None:
            return im
        best = min(
            circles[0],
            key=lambda c: (float(c[0]) - sw / 2.0) ** 2 + (float(c[1]) - sh / 2.0) ** 2,
        )
        cx_s, cy_s, r_s = float(best[0]), float(best[1]), float(best[2])
        cx, cy, r = cx_s / scale, cy_s / scale, r_s / scale
        if abs(cx - w / 2.0) > w * 0.22 or abs(cy - h / 2.0) > h * 0.22:
            return im
        # Confirm the ring immediately surrounding the coin (1.15r..1.65r) is light 2x2
        # cardboard, even when the flip itself sits on a dark mat.
        yy, xx = np.ogrid[:sh, :sw]
        dist_sq = (xx - cx_s) ** 2 + (yy - cy_s) ** 2
        ring_mask = (dist_sq >= (r_s * 1.15) ** 2) & (dist_sq <= (r_s * 1.65) ** 2)
        if not np.any(ring_mask) or float(np.median(gray[ring_mask])) < 130.0:
            return im
        pad = r * 1.18
        cx1, cy1 = max(0, int(round(cx - pad))), max(0, int(round(cy - pad)))
        cx2, cy2 = min(w, int(round(cx + pad))), min(h, int(round(cy + pad)))
        if (cx2 - cx1) < 64 or (cy2 - cy1) < 64 or (cx2 - cx1) >= int(w * 0.85):
            return im
        return rgb.crop((cx1, cy1, cx2, cy2))
    except Exception:
        return im


def _build_vision_composite(
    images: list[tuple[bytes, str]], max_side: int = 768
) -> list[tuple[bytes, str]]:
    """
    Combine 2..4 prepared images into a single 1x2 or 2x2 grid composite JPEG
    (<= max_side px) to cut Vision AI image token usage while preserving all photos.
    """
    if not images:
        return images
    if len(images) == 1:
        try:
            from apps.catalog.image_io import safe_open_image, strip_image_metadata

            im, _ = safe_open_image(images[0][0], draft_max_dimension=max_side)
            cropped = _crop_2x2_flip_coin_window_for_vision(im)
            if cropped is im and max(im.size) <= max_side:
                return images
            im = cropped.convert("RGB")
            im.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            clean = strip_image_metadata(im)
            out = io.BytesIO()
            clean.save(out, format="JPEG", quality=88, optimize=True)
            return [(out.getvalue(), "image/jpeg")]
        except Exception:
            return images
    try:
        from apps.catalog.image_io import safe_open_image, strip_image_metadata

        decoded: list[Image.Image] = []
        for raw, _ in images[:4]:
            im, _ = safe_open_image(raw, draft_max_dimension=max_side)
            decoded.append(_crop_2x2_flip_coin_window_for_vision(im).convert("RGB"))
        cols = 2
        rows = 1 if len(decoded) <= 2 else 2
        cell_max = max(128, (max_side - 8) // 2)
        resized = []
        for im in decoded:
            copy_im = im.copy()
            copy_im.thumbnail((cell_max, cell_max), Image.Resampling.LANCZOS)
            resized.append(copy_im)
        gap = 8
        cell_w = max(im.width for im in resized)
        cell_h = max(im.height for im in resized)
        total_w = cols * cell_w + (cols - 1) * gap
        total_h = rows * cell_h + (rows - 1) * gap
        canvas = Image.new("RGB", (total_w, total_h), (24, 24, 28))
        for idx, im in enumerate(resized):
            r_idx, c_idx = divmod(idx, cols)
            x = c_idx * (cell_w + gap) + (cell_w - im.width) // 2
            y = r_idx * (cell_h + gap) + (cell_h - im.height) // 2
            canvas.paste(im, (x, y))
        if max(canvas.size) > max_side:
            canvas.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        clean = strip_image_metadata(canvas)
        out = io.BytesIO()
        clean.save(out, format="JPEG", quality=90, optimize=True)
        return [(out.getvalue(), "image/jpeg")]
    except Exception:
        return images


def _build_corpus_rag_context(
    ocr_text: str,
    hints: dict[str, Any],
    static_match: dict[str, Any] | None,
) -> list[str]:
    """Return up to 3 concise local corpus grounding facts for the USER prompt portion only."""
    facts: list[str] = []
    if static_match and static_match.get("candidate"):
        c = static_match["candidate"]
        s = static_match.get("specs") or {}
        parts = [f"Candidate: {c.get('title', '')}"]
        if s.get("mintage"):
            parts.append(f"mintage={s['mintage']}")
        if s.get("survival_estimate_total"):
            parts.append(f"survival={s['survival_estimate_total']}")
        if s.get("gross_weight_grams"):
            parts.append(f"wt={s['gross_weight_grams']}g")
        if s.get("diameter_mm"):
            parts.append(f"dia={s['diameter_mm']}mm")
        facts.append(", ".join(parts))
    if ocr_text:
        try:
            from apps.catalog.reference_data.refiners import lookup_refiner_stamp

            ref = lookup_refiner_stamp(ocr_text)
            if ref and ref.get("canonical_name"):
                dims = f" dims={ref['bar_dimensions_mm']}mm" if ref.get("bar_dimensions_mm") else ""
                facts.append(f"Refiner match: {ref['canonical_name']} ({ref.get('refiner_accreditation', '')}{dims})")
        except Exception as exc:
            logger.debug("Refiner stamp RAG lookup skipped: %s", exc)
    if hints.get("serial_number"):
        facts.append(f"Detected serial: {hints['serial_number']}")
    return facts[:3]


def _enrich_preview_from_corpus(enriched: dict[str, Any], ocr_text: str, hints: dict[str, Any], specs: dict[str, Any]) -> None:
    """Lift corpus survival, refiner, star-note, and card metadata into scan preview candidate."""
    for key in (
        "survival_estimate_total",
        "survival_estimate_ms65",
        "key_date_tier",
        "refiner_id",
        "bar_dimensions_mm",
        "specific_gravity_target",
        "is_star_note",
        "star_note_rarity_tier",
        "card_game",
        "set_code",
        "card_number",
        "rarity",
    ):
        if key in specs and specs.get(key) not in (None, "", [], {}):
            enriched.setdefault(key, specs[key])
    if specs.get("acoustic_scoring_available") and specs.get("ping_frequency_hz_target") not in (None, ""):
        enriched.setdefault("ping_frequency_hz_target", specs["ping_frequency_hz_target"])
    try:
        from apps.catalog.reference_data.refiners import lookup_refiner_stamp

        ref = lookup_refiner_stamp(f"{enriched.get('title') or ''} {ocr_text}")
        if ref:
            enriched.setdefault("refiner_id", ref.get("refiner_id") or "")
            if ref.get("bar_dimensions_mm"):
                enriched.setdefault("bar_dimensions_mm", ref["bar_dimensions_mm"])
    except Exception as exc:
        logger.debug("Refiner stamp preview enrichment skipped: %s", exc)
    if enriched.get("category") in ("COIN", "SLAB", "ROUND") and not enriched.get("survival_estimate_total"):
        try:
            from apps.catalog.hydration import _lookup_coin_master_row

            cmc = _lookup_coin_master_row(
                str(enriched.get("series") or ""),
                str(enriched.get("title") or ""),
                str(enriched.get("year") or ""),
                str(enriched.get("mint_mark") or ""),
            )
            if cmc:
                if cmc.get("survival_estimate_total"):
                    enriched["survival_estimate_total"] = int(cmc["survival_estimate_total"])
                if cmc.get("original_mintage") and not enriched.get("mintage"):
                    enriched["mintage"] = int(cmc["original_mintage"])
                if cmc.get("key_date_tier") and not enriched.get("key_date_tier"):
                    enriched["key_date_tier"] = str(cmc["key_date_tier"]).upper()
        except Exception as exc:
            logger.debug("Coin master row preview enrichment skipped: %s", exc)
    if enriched.get("serial_number") and not enriched.get("star_note_rarity_tier"):
        try:
            from apps.catalog.reference_data.banknote_guru import analyze_us_serial, lookup_star_note_run

            sn = str(enriched["serial_number"])
            analysis = analyze_us_serial(sn)
            if isinstance(analysis, dict) and (analysis.get("is_star_note") or "*" in sn):
                enriched["is_star_note"] = True
                m_digits = re.search(r"(\d{1,8})", sn)
                m_frb = re.match(r"^[A-Z]?([A-L])\d{8}", sn.strip().upper())
                series_cand = str(enriched.get("series_year") or enriched.get("year") or "").strip()
                denom_cand = str(enriched.get("denomination") or "").strip()
                if m_digits and series_cand and denom_cand:
                    star = lookup_star_note_run(
                        series_cand,
                        denom_cand,
                        m_frb.group(1) if m_frb else "",
                        int(m_digits.group(1)),
                        block=str(analysis.get("prefix") or ""),
                    )
                    if isinstance(star, dict) and star.get("star_note_rarity_tier"):
                        enriched["star_note_rarity_tier"] = star["star_note_rarity_tier"]
        except Exception as exc:
            logger.debug("Star note preview enrichment skipped: %s", exc)


def _record_vision_success(
    workspace: Workspace,
    provider_used: str,
    res: dict[str, Any],
    images: list[tuple[bytes, str]],
    barcode_hint: str | None,
    intake_mode: str,
    warning: str | None = None,
    quota_deferred: bool = False,
    cache_result: bool = True,
    *,
    ocr_text: str = "",
    deadline: float | None = None,
    stage_a_checked: set[tuple[str, str]] | None = None,
    gate_decision: str | None = None,
    local_confidence: float | None = None,
    escalation_reasons: list[str] | None = None,
    precomputed_quality: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    effective_ocr = ocr_text or str((res.get("raw") or {}).get("ocr_text") or "")
    candidate = _normalize_candidate(res["parsed"], barcode_hint, ocr_text=effective_ocr)
    if (
        deadline is not None
        and provider_used not in ("CERT_LOOKUP", "CACHE", "MANUAL")
    ):
        candidate = _confirm_slab_candidate_with_authority(
            candidate,
            workspace=workspace,
            deadline=deadline,
            stage_a_checked=stage_a_checked,
        )
    if provider_used in ("LOCAL_CATALOG", "COLLECTION_LEARNING") and "catalog_matcher_version" not in candidate:
        from apps.catalog.reference_catalog import CATALOG_MATCHER_VERSION

        candidate["catalog_matcher_version"] = CATALOG_MATCHER_VERSION
    grounded = bool(
        barcode_hint
        or str(candidate.get("cert_number") or "").strip()
        or float(candidate.get("ai_confidence") or 0.0) >= 0.55
    )
    candidate = _enrich_identify_taxonomy(candidate, grounded=grounded)
    if (
        cache_result
        and not quota_deferred
        and provider_used not in ("MANUAL", "CACHE")
        and float(candidate.get("ai_confidence") or 0.0) >= 0.70
    ):
        try:
            from apps.vision.cache import store_image_cache

            store_image_cache(workspace, images, provider_used, candidate)
        except Exception as exc:
            logger.debug("Skipped vision image cache store: %s", exc)
    job = IdentificationJob.objects.create(
        workspace=workspace,
        status=IdentificationJob.Status.SUCCEEDED,
        provider_used=provider_used,
        parsed_candidate=candidate,
        raw_response=res.get("raw") or {},
    )
    verification_status, verification_warnings = _invoke_image_verification(
        images, res["parsed"], intake_mode, precomputed_quality=precomputed_quality
    )
    cand_metal = str(candidate.get("metal_type") or "").upper()
    cand_cat = str(candidate.get("category") or "").upper()
    try:
        cand_weight = float(candidate.get("weight_value") or 0)
    except (TypeError, ValueError):
        cand_weight = 0.0
    try:
        cand_gross = float(candidate.get("gross_weight_grams") or 0)
    except (TypeError, ValueError):
        cand_gross = 0.0
    if (
        cand_metal in {"GOLD", "SILVER", "PLATINUM", "PALLADIUM", "COPPER"}
        and cand_cat in {"BAR", "ROUND", "COIN", "SLAB"}
        and cand_weight <= 0.0
        and cand_gross <= 0.0
    ):
        weight_warning = (
            f"Stamped weight could not be verified automatically for this {cand_metal.title()} "
            f"{cand_cat.lower()}; confirm the exact weight (e.g. 1/1000 oz, 1/10 oz, 1 oz, or 1 kg) before saving."
        )
        verification_warnings = list(verification_warnings or [])
        if weight_warning not in verification_warnings:
            verification_warnings.append(weight_warning)
        if verification_status != "FLAGGED":
            verification_status = "FLAGGED"
    return {
        "job_id": str(job.id),
        "provider_used": provider_used,
        "candidate": candidate,
        "taxonomy_path": candidate.get("taxonomy_path") or "",
        "field_confidences": candidate.get("field_confidences") or {},
        "warning": warning,
        "verification_status": verification_status,
        "verification_warnings": verification_warnings,
        "cert_verification_status": str(candidate.get("cert_verification_status") or ""),
        "cert_verification_source": str(candidate.get("cert_verification_source") or ""),
        "cert_verification_url": str(
            candidate.get("cert_verification_url") or candidate.get("verification_url") or ""
        ),
        "cert_warnings": list(candidate.get("cert_warnings") or []),
        "quota_deferred": quota_deferred,
        "gate_decision": gate_decision
        or (
            "LOCAL_PASS"
            if provider_used in ("LOCAL_CATALOG", "COLLECTION_LEARNING", "CERT_LOOKUP", "CACHE")
            else "ESCALATED_TEXT_LLM"
            if provider_used == "OCR_TEXT"
            else "DEFERRED_OFFLINE"
            if quota_deferred
            else "ESCALATED_VISION"
        ),
        "local_confidence": (
            round(float(local_confidence), 4)
            if local_confidence is not None
            else round(float(candidate.get("ai_confidence") or 0.0), 4)
        ),
        "escalation_reasons": list(escalation_reasons or []),
    }


def _cert_lookup_is_sufficient(parsed: dict[str, Any]) -> bool:
    grade = str(parsed.get("grade") or "").strip()
    catalog = parsed.get("catalog_numbers") or {}
    has_catalog = isinstance(catalog, dict) and any(str(v or "").strip() for v in catalog.values())
    return bool(
        grade
        and (
            str(parsed.get("title") or "").strip()
            or str(parsed.get("year") or "").strip()
            or str(parsed.get("denomination") or "").strip()
            or has_catalog
        )
    )


def _parsed_from_cert_lookup(hints: dict[str, Any], lookup: dict[str, Any]) -> dict[str, Any]:
    raw = lookup.get("raw") if isinstance(lookup.get("raw"), dict) else {}
    specs = lookup.get("specs") if isinstance(lookup.get("specs"), dict) else {}
    catalog = (
        lookup.get("catalog_numbers")
        if isinstance(lookup.get("catalog_numbers"), dict) and lookup.get("catalog_numbers")
        else specs.get("catalog_numbers") if isinstance(specs.get("catalog_numbers"), dict) else {}
    )
    status = str(lookup.get("cert_verification_status") or lookup.get("verification_status") or "VERIFIED").upper()
    parsed: dict[str, Any] = {
        "category": "SLAB",
        "title": str(
            lookup.get("title") or raw.get("Name") or raw.get("Title") or raw.get("CoinName") or ""
        ).strip(),
        "year": str(lookup.get("year") or raw.get("Year") or "").strip(),
        "denomination": str(lookup.get("denomination") or raw.get("Denomination") or "").strip(),
        "mint_mark": str(lookup.get("mint_mark") or specs.get("mint_mark") or raw.get("MintMark") or "").strip(),
        "series": str(lookup.get("series") or specs.get("series") or "").strip(),
        "variety": str(lookup.get("variety") or specs.get("variety") or "").strip(),
        "grade": str(lookup.get("grade") or raw.get("Grade") or raw.get("GradeName") or "").strip(),
        "designation": str(lookup.get("designation") or specs.get("designation") or raw.get("Designation") or "").strip(),
        "is_details_grade": bool(lookup.get("is_details_grade") or specs.get("is_details_grade")),
        "country": str(lookup.get("country") or specs.get("country") or "").strip(),
        "composition": str(lookup.get("composition") or specs.get("composition") or "").strip(),
        "metal_type": str(lookup.get("metal_type") or specs.get("metal_type") or "").strip(),
        "weight": str(lookup.get("weight") or specs.get("weight") or "").strip(),
        "grading_service": hints.get("grading_service") or lookup.get("grading_service") or "",
        "cert_number": hints.get("cert_number") or lookup.get("cert_number") or "",
        "catalog_numbers": catalog,
        "ai_confidence": 0.95 if status == "VERIFIED" else 0.9,
        "cert_verification_status": status,
        "cert_verification_source": str(
            lookup.get("cert_verification_source") or lookup.get("source") or hints.get("grading_service") or ""
        ),
        "cert_verification_url": str(
            lookup.get("cert_verification_url") or lookup.get("verification_url") or ""
        ),
        "cert_verified": status in {"VERIFIED", "MISMATCH"},
        "cert_warnings": list(lookup.get("warnings") or []),
        "cert_discrepancies": list(lookup.get("discrepancies") or []),
    }
    for key in (
        "population",
        "population_higher",
        "official_images",
        "gross_weight_grams",
        "diameter_mm",
        "mintage",
        "designer",
        "edge_type",
        "set_name",
        "card_number",
    ):
        val = lookup.get(key) if lookup.get(key) is not None else specs.get(key)
        if val not in (None, "", [], {}):
            parsed[key] = val
    for key, value in specs.items():
        if key not in parsed and value not in (None, "", [], {}):
            parsed[key] = value
    if lookup.get("verification_url"):
        parsed["verification_url"] = lookup["verification_url"]
    return parsed


def _apply_authority_fields_to_candidate(
    candidate: dict[str, Any], lookup: dict[str, Any]
) -> dict[str, Any]:
    """Authoritatively merge verified cert facts over AI/OCR guesses."""
    status = str(lookup.get("cert_verification_status") or "VERIFIED").upper()
    url = str(lookup.get("cert_verification_url") or lookup.get("verification_url") or "")
    source = str(lookup.get("cert_verification_source") or lookup.get("source") or "")
    specs = lookup.get("specs") if isinstance(lookup.get("specs"), dict) else {}

    candidate["category"] = "SLAB"
    candidate["cert_verified"] = True
    candidate["cert_verification_status"] = status
    candidate["cert_verification_source"] = source
    candidate["cert_verification_url"] = url
    if url:
        candidate["verification_url"] = url
    if lookup.get("warnings"):
        candidate["cert_warnings"] = list(lookup["warnings"])
    if lookup.get("discrepancies"):
        candidate["cert_discrepancies"] = list(lookup["discrepancies"])

    for field in (
        "title",
        "year",
        "denomination",
        "mint_mark",
        "series",
        "variety",
        "grade",
        "designation",
        "country",
        "composition",
        "metal_type",
        "weight",
        "gross_weight_grams",
        "diameter_mm",
        "mintage",
        "designer",
        "edge_type",
        "population",
        "population_higher",
        "official_images",
        "set_name",
        "card_number",
    ):
        val = lookup.get(field) if lookup.get(field) not in (None, "", [], {}) else specs.get(field)
        if val not in (None, "", [], {}):
            candidate[field] = val
    if lookup.get("is_details_grade") or specs.get("is_details_grade"):
        candidate["is_details_grade"] = True
    cats = lookup.get("catalog_numbers") or specs.get("catalog_numbers")
    if isinstance(cats, dict) and cats:
        merged_cats = dict(candidate.get("catalog_numbers") or {})
        merged_cats.update({str(k): str(v) for k, v in cats.items() if v not in (None, "")})
        candidate["catalog_numbers"] = merged_cats
    return candidate


def _confirm_slab_candidate_with_authority(
    candidate: dict[str, Any],
    *,
    workspace: Workspace,
    deadline: float,
    stage_a_checked: set[tuple[str, str]] | None = None,
) -> dict[str, Any]:
    """Stage B post-OCR_TEXT / post-Vision slab certification confirmation."""
    from apps.catalog.reference_data.cert_patterns import build_cert_verification_url
    from apps.valuation.providers import lookup_cert_metadata

    service = str(candidate.get("grading_service") or "").strip().upper()
    cert = str(candidate.get("cert_number") or "").strip()
    if not service or service == "NONE" or not cert:
        return candidate
    if candidate.get("cert_verified"):
        return candidate

    static_url = build_cert_verification_url(service, cert) or ""
    if stage_a_checked is not None and (service, cert) in stage_a_checked:
        candidate.setdefault("cert_verification_status", "UNVERIFIED")
        if static_url:
            candidate.setdefault("cert_verification_url", static_url)
            candidate.setdefault("verification_url", static_url)
        return candidate

    remaining = deadline - time.monotonic()
    if remaining < 5.0:
        logger.info("Skipping Stage B cert confirmation; under 5 seconds remain")
        candidate.setdefault("cert_verification_status", "UNVERIFIED")
        if static_url:
            candidate.setdefault("cert_verification_url", static_url)
            candidate.setdefault("verification_url", static_url)
        return candidate

    try:
        lookup = lookup_cert_metadata(
            service,
            cert,
            pcgs_token=_get_secret(workspace, ProviderCredential.Provider.PCGS) or None,
            psa_token=_get_secret(workspace, ProviderCredential.Provider.PSA_API_TOKEN) or None,
            ngc_token=_get_secret(workspace, ProviderCredential.Provider.NGC) or None,
            timeout=min(4.0, max(1.0, remaining - 1.0)),
            workspace=workspace,
            claimed=candidate,
        )
    except Exception as exc:
        logger.warning("Stage B cert confirmation failed: %s", _sanitize_error_message(str(exc)))
        candidate["cert_verification_status"] = "UNVERIFIED"
        if static_url:
            candidate["cert_verification_url"] = static_url
            candidate["verification_url"] = static_url
        return candidate

    if not isinstance(lookup, dict):
        candidate["cert_verification_status"] = "UNVERIFIED"
        if static_url:
            candidate["cert_verification_url"] = static_url
            candidate["verification_url"] = static_url
        return candidate

    status = str(lookup.get("cert_verification_status") or "").upper()
    if not status and _cert_lookup_is_sufficient(_parsed_from_cert_lookup({"grading_service": service, "cert_number": cert}, lookup)):
        status = "VERIFIED"
        lookup = dict(lookup, cert_verification_status="VERIFIED")

    if status in {"VERIFIED", "MISMATCH"}:
        return _apply_authority_fields_to_candidate(candidate, lookup)

    url = str(lookup.get("cert_verification_url") or lookup.get("verification_url") or static_url)
    candidate["cert_verification_status"] = status if status == "NOT_FOUND" else "UNVERIFIED"
    candidate["cert_verification_source"] = str(lookup.get("cert_verification_source") or lookup.get("source") or service)
    if url:
        candidate["cert_verification_url"] = url
        candidate["verification_url"] = url
    if lookup.get("warnings"):
        candidate["cert_warnings"] = list(lookup["warnings"])
    return candidate


_PLATFORM_OLLAMA_COOLDOWN_KEY = "vision:platform_ollama:cooldown"


def _is_platform_ollama_in_cooldown() -> bool:
    try:
        return bool(cache.get(_PLATFORM_OLLAMA_COOLDOWN_KEY))
    except Exception:
        return False


def _mark_platform_ollama_cooldown() -> None:
    ttl = max(1, _get_platform_int("PLATFORM_OLLAMA_COOLDOWN_SECONDS", 60))
    try:
        cache.set(_PLATFORM_OLLAMA_COOLDOWN_KEY, 1, timeout=ttl)
    except Exception as exc:
        logger.debug("Could not persist platform Ollama cooldown: %s", exc)


def _ollama_result_needs_cloud_verification(
    parsed: dict[str, Any],
    ocr_text: str = "",
) -> str | None:
    """Return an escalation reason when local Ollama output has a physical or OCR contradiction."""
    cat = str(parsed.get("category") or "").upper()
    country = str(parsed.get("country") or "").upper()
    title = str(parsed.get("title") or "")
    series = str(parsed.get("series") or "")
    denom = str(parsed.get("denomination") or "")
    metal = str(parsed.get("metal_type") or "").upper()
    blob = f"{title} {series} {denom}".upper()
    is_us = any(tok in country for tok in ("UNITED STATES", "USA", "U.S.")) or country == "US"

    # 1) Pre-1965 US 90% silver coinage mislabeled as CLAD / NONE (e.g. 1954 Roosevelt Dime CLAD)
    year_m = re.search(r"\b(1[7-9]\d{2}|20\d{2})\b", str(parsed.get("year") or ""))
    year_int = int(year_m.group(1)) if year_m else None
    is_us_silver_denom = bool(
        re.search(
            r"\b(?:DIME|10\s*CENTS?|ROOSEVELT|MERCURY|QUARTER|25\s*CENTS?|WASHINGTON|STANDING\s+LIBERTY|HALF\s+DOLLAR|50\s*CENTS?|KENNEDY|FRANKLIN|WALKING\s+LIBERTY)\b",
            blob,
        )
    )
    if (
        cat in {"COIN", "SLAB", ""}
        and (is_us or not country)
        and year_int is not None
        and year_int <= 1964
        and is_us_silver_denom
        and metal in {"CLAD", "NONE", ""}
    ):
        return f"Pre-1965 US coin ({year_int}) labeled metal_type={metal or 'NONE'}"

    # 2) Purity leaked into weight_value (e.g. 0.999 OZ_AVDP)
    try:
        wv = float(parsed.get("weight_value") or 0)
    except (TypeError, ValueError):
        wv = 0.0
    if abs(wv - 0.999) < 1e-6 or abs(wv - 0.9999) < 1e-6:
        return "Suspicious weight_value matching purity (0.999)"

    # 3) Explicit OCR denomination contradicts VLM denomination/title
    ocr_u = (ocr_text or "").upper()
    if ocr_u:
        if re.search(r"\bQUARTER\s+DOLLAR\b|\b25\s*CENTS?\b", ocr_u) and re.search(
            r"\bDIME\b|\b10\s*CENTS?\b", blob
        ):
            return "OCR says QUARTER DOLLAR while Ollama says Dime"
        if re.search(r"\bONE\s+DIME\b|\b10\s*CENTS?\b", ocr_u) and re.search(
            r"\bQUARTER\b|\bDOLLAR\b|\b25\s*CENTS?\b", blob
        ):
            return "OCR says ONE DIME while Ollama says Quarter/Dollar"
        if re.search(r"\bHALF\s+DOLLAR\b|\b50\s*CENTS?\b", ocr_u) and re.search(
            r"\bDIME\b|\bQUARTER\b", blob
        ):
            return "OCR says HALF DOLLAR while Ollama says Dime/Quarter"

    # 4) Pre-1965 US Dime/Quarter guesses without explicit OCR denomination confirmation
    if (
        cat in {"COIN", "SLAB", ""}
        and (is_us or not country)
        and year_int is not None
        and year_int <= 1964
    ):
        if re.search(r"\b(?:DIME|10\s*CENTS?|ROOSEVELT|MERCURY)\b", blob) and not re.search(
            r"\b(?:ONE\s+DIME|10\s*CENTS?)\b", ocr_u
        ):
            return f"Pre-1965 US Dime ({year_int}) unconfirmed by OCR"
        if re.search(r"\b(?:QUARTER|25\s*CENTS?|WASHINGTON|STANDING\s+LIBERTY)\b", blob) and not re.search(
            r"\b(?:QUARTER\s+DOLLAR|25\s*CENTS?)\b", ocr_u
        ):
            return f"Pre-1965 US Quarter ({year_int}) unconfirmed by OCR"

    # 5) High-confusion modern US designs (Silver Eagle / Innovation Dollar / Women Quarters)
    # without matching OCR denomination confirmation
    if re.search(r"\b(?:AMERICAN\s+SILVER\s+EAGLE|AMERICAN\s+INNOVATION\s+DOLLAR)\b", blob) and not re.search(
        r"\b(?:ONE\s+DOLLAR|SILVER\s+EAGLE|1\s*OZ)\b", ocr_u
    ):
        return "Dollar/Eagle guess unconfirmed by OCR"
    if re.search(r"\bAMERICAN\s+WOMEN\s+QUARTERS?\b", blob) and not re.search(
        r"\b(?:QUARTER\s+DOLLAR|25\s*CENTS?)\b", ocr_u
    ):
        return "American Women Quarter guess unconfirmed by OCR"
    return None


def _identify_with_platform_ollama(
    *,
    workspace: Workspace,
    images: list[tuple[bytes, str]],
    prompt: str,
    barcode_hint: str | None,
    intake_mode: str,
    deadline: float,
    provider_errors: list[str],
    cache_result: bool = True,
    ocr_text: str = "",
    ocr_hints: dict[str, Any] | None = None,
    stage_a_checked: set[tuple[str, str]] | None = None,
    vision_images: list[tuple[bytes, str]] | None = None,
    precomputed_quality: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Unmetered server-side self-hosted Ollama VLM tier (Stage 2C) before Platform Gemini."""
    from apps.accounts.platform_settings import get_platform_setting
    from apps.accounts.platform_vision import platform_gemini_api_key

    platform_url = get_platform_setting("PLATFORM_OLLAMA_URL", "").strip()
    if not platform_url:
        return None
    if _is_platform_ollama_in_cooldown():
        provider_errors.append("Platform Ollama: Skipped (circuit-breaker cooldown active)")
        return None

    has_cloud_fallback = bool(platform_gemini_api_key())
    remaining = deadline - time.monotonic()
    if has_cloud_fallback and remaining < 10.0:
        provider_errors.append("Platform Ollama: Skipped (reserving budget for Platform Gemini)")
        return None
    if not has_cloud_fallback and remaining < 5.0:
        provider_errors.append("Platform Ollama: Skipped (request time budget exhausted)")
        return None

    max_timeout = _get_platform_float("PLATFORM_OLLAMA_TIMEOUT_SECONDS", 28.0)
    timeout = (
        min(max_timeout, remaining - 8.0)
        if has_cloud_fallback
        else min(max_timeout, max(5.0, remaining - 2.0))
    )
    model_name = (
        get_platform_setting("PLATFORM_OLLAMA_VISION_MODEL", "qwen3-vl:8b").strip()
        or "qwen3-vl:8b"
    )
    min_conf = _get_platform_float("PLATFORM_OLLAMA_MIN_CONFIDENCE", 0.70)
    try:
        source_images = (
            vision_images
            if vision_images is not None
            else _prepare_images_for_vision(images, max_dimension=1280)
        )
        ollama_images = _build_vision_composite(source_images, max_side=1280)
        res = _call_ollama_vision(
            ollama_images,
            platform_url,
            model_name,
            _build_ollama_prompt(prompt),
            timeout=max(3.0, timeout),
        )
        parsed = dict(res.get("parsed") or {})
        if ocr_hints and ocr_hints.get("has_usable_hints"):
            parsed = _merge_ocr_hints_into_parsed(parsed, ocr_hints)
            res["parsed"] = parsed
        title = str(parsed.get("title") or "").strip()
        try:
            conf = float(parsed.get("ai_confidence") or 0.0)
        except (TypeError, ValueError):
            conf = 0.0
        if (not title or conf < min_conf) and has_cloud_fallback:
            provider_errors.append(
                "Platform Ollama: low confidence or empty title; escalating to Platform Gemini"
            )
            return None
        if has_cloud_fallback:
            contradiction = _ollama_result_needs_cloud_verification(parsed, ocr_text)
            if contradiction:
                provider_errors.append(
                    f"Platform Ollama: {contradiction}; escalating to Platform Gemini"
                )
                return None
        if not title:
            provider_errors.append("Platform Ollama: returned empty title")
            return None
        logger.info(
            "platform_ollama identify user_id=%s workspace_id=%s model=%s",
            workspace.owner_id,
            workspace.id,
            model_name,
        )
        return _record_vision_success(
            workspace,
            "PLATFORM_OLLAMA",
            res,
            images,
            barcode_hint,
            intake_mode,
            cache_result=cache_result,
            ocr_text=ocr_text,
            deadline=deadline,
            stage_a_checked=stage_a_checked,
            precomputed_quality=precomputed_quality,
        )
    except Exception as exc:
        _mark_platform_ollama_cooldown()
        err_msg = _sanitize_error_message(str(exc))
        logger.warning("Platform Ollama vision failed: %s", err_msg)
        provider_errors.append(f"Platform Ollama: {err_msg}")
        return None


def _identify_with_platform_gemini(
    *,
    workspace: Workspace,
    images: list[tuple[bytes, str]],
    compact_vision_images: list[tuple[bytes, str]],
    prompt: str,
    barcode_hint: str | None,
    intake_mode: str,
    deadline: float,
    provider_errors: list[str],
    cache_result: bool = True,
    ocr_text: str = "",
    stage_a_checked: set[tuple[str, str]] | None = None,
    precomputed_quality: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Metered server-key Gemini when the vault has no vision BYOK credential."""
    from apps.accounts.platform_vision import (
        PlatformVisionQuotaExceeded,
        platform_gemini_api_key,
        platform_gemini_model,
        refund_platform_vision_unit,
        reserve_platform_vision_unit,
    )

    api_key = platform_gemini_api_key()
    if not api_key:
        return None
    remaining = deadline - time.monotonic()
    if remaining < 5.0:
        provider_errors.append("Platform Gemini: Skipped (request time budget exhausted)")
        return None

    owner = workspace.owner
    reserved = False
    try:
        reserved = reserve_platform_vision_unit(owner)
    except PlatformVisionQuotaExceeded:
        raise
    try:
        primary_model = platform_gemini_model()
        gemini_models = (primary_model,) + tuple(
            m for m in GEMINI_VISION_MODELS if m != primary_model
        )
        res = _call_gemini_vision(
            compact_vision_images,
            api_key,
            prompt,
            timeout=min(25.0, max(5.0, remaining)),
            models=gemini_models,
        )
        # Do not log api_key. Provider name only.
        logger.info(
            "platform_gemini identify user_id=%s workspace_id=%s",
            owner.id,
            workspace.id,
        )
        return _record_vision_success(
            workspace,
            "PLATFORM_GEMINI",
            res,
            images,
            barcode_hint,
            intake_mode,
            cache_result=cache_result,
            ocr_text=ocr_text,
            deadline=deadline,
            stage_a_checked=stage_a_checked,
            precomputed_quality=precomputed_quality,
        )
    except Exception as exc:
        if reserved:
            refund_platform_vision_unit(owner)
        err_msg = _sanitize_error_message(str(exc))
        logger.warning("Platform Gemini vision failed: %s", err_msg)
        provider_errors.append(f"Platform Gemini: {err_msg}")
        return None


def _try_live_cert_identification(
    *,
    workspace: Workspace,
    hints: dict[str, Any],
    images: list[tuple[bytes, str]],
    barcode_hint: str | None,
    intake_mode: str,
    deadline: float,
    stage_a_checked: set[tuple[str, str]] | None = None,
) -> dict[str, Any] | None:
    """Return a CERT_LOOKUP success, or None to continue the cascade.

    Live HTTP is skipped when fewer than 8 seconds remain. A verification URL
    alone or UNVERIFIED/NOT_FOUND result does not finish identification.
    """
    service = str(hints.get("grading_service") or "").strip().upper()
    cert = str(hints.get("cert_number") or "").strip()
    if not service or service == "NONE" or not cert:
        return None
    from apps.vision.cache import lookup_cert_cache

    cached = lookup_cert_cache(service, cert, workspace=workspace)
    if isinstance(cached, dict):
        cached_status = str(cached.get("verification_status") or cached.get("cert_verification_status") or "VERIFIED").upper()
        if cached_status == "NOT_FOUND":
            if stage_a_checked is not None:
                stage_a_checked.add((service, cert))
            hints["cert_verification_status"] = "NOT_FOUND"
            return None
        parsed = _parsed_from_cert_lookup(hints, cached)
        if _cert_lookup_is_sufficient(parsed) and "market_value" not in cached:
            return _record_vision_success(
                workspace,
                "CERT_LOOKUP",
                {"parsed": parsed, "raw": {}},
                images,
                barcode_hint,
                intake_mode,
                warning="Identified from shared cert identity (0 AI tokens).",
            )
    remaining = deadline - time.monotonic()
    if remaining < 8.0:
        logger.info("Skipping live cert lookup; under 8 seconds remain")
        return None
    if stage_a_checked is not None:
        stage_a_checked.add((service, cert))
    from apps.valuation.providers import lookup_cert_metadata

    try:
        lookup = lookup_cert_metadata(
            service,
            cert,
            pcgs_token=_get_secret(workspace, ProviderCredential.Provider.PCGS) or None,
            psa_token=_get_secret(workspace, ProviderCredential.Provider.PSA_API_TOKEN) or None,
            ngc_token=_get_secret(workspace, ProviderCredential.Provider.NGC) or None,
            timeout=min(6.0, max(1.0, remaining - 2.0)),
            workspace=workspace,
        )
    except Exception as exc:
        logger.warning("Live cert lookup failed: %s", _sanitize_error_message(str(exc)))
        return None
    if not isinstance(lookup, dict):
        return None
    status = str(lookup.get("cert_verification_status") or "").upper()
    if status in {"NOT_FOUND", "UNVERIFIED"}:
        if lookup.get("verification_url"):
            hints["verification_url"] = lookup["verification_url"]
        hints["cert_verification_status"] = status
        return None
    parsed = _parsed_from_cert_lookup(hints, lookup)
    if not _cert_lookup_is_sufficient(parsed):
        if lookup.get("verification_url"):
            hints["verification_url"] = lookup["verification_url"]
        return None
    return _record_vision_success(
        workspace,
        "CERT_LOOKUP",
        {"parsed": parsed, "raw": lookup.get("raw") or {}},
        images,
        barcode_hint,
        intake_mode,
        warning="Identified from the grading service cert lookup (0 AI tokens).",
    )


_OCR_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _merge_ocr_texts(
    primary: str | None,
    secondary: str | None,
    *,
    max_chars: int = 4000,
) -> str:
    """Merge onboard/client OCR text and server OCR text with case-insensitive line deduplication."""
    lines: list[str] = []
    seen: set[str] = set()
    for source in (primary, secondary):
        if not source:
            continue
        cleaned = _OCR_CONTROL_RE.sub("", str(source))
        for raw_line in cleaned.splitlines():
            trimmed = raw_line.strip()
            if not trimmed:
                continue
            key = trimmed.casefold()
            if key not in seen:
                seen.add(key)
                lines.append(trimmed)
    return "\n".join(lines)[:max_chars]


def identify_images(
    images: list[tuple[bytes, str]],
    workspace: Workspace,
    barcode_hint: str | None = None,
    intake_mode: str = "camera",
    identify_mode: str = "full",
    force_vision_ai: bool = False,
    allow_ai_escalation: bool = True,
    client_ocr_text: str | None = None,
) -> dict[str, Any]:
    """
    Identify item metadata using a local-first cascade:
      1. Exact SHA-256 / perceptual dHash image cache (0 tokens)
      2. Local QR/barcode + RapidOCR + CertLookupCache + static reference catalog (0 tokens)
      3. Text-only LLM structuring when OCR yields rich text (no image tokens)
      4. Compact composite Vision AI (Gemini -> Groq -> OpenRouter -> Ollama)
    When ``identify_mode == 'fast_local'``, stops after Step 2 (zero LLM calls).
    """
    from apps.catalog.reference_catalog import match_static_reference
    from apps.vision.cache import lookup_cert_cache, lookup_image_cache
    from apps.vision.confidence_gate import evaluate_confidence_gate, is_ocr_text_confident

    started_at = time.monotonic()
    deadline = started_at + 42.0
    ocr_ms = 0
    vision_started_at: float | None = None

    def _log_identify_timing(result_obj: dict[str, Any], errors: list[str] | None = None) -> dict[str, Any]:
        now = time.monotonic()
        total_ms = int((now - started_at) * 1000)
        vision_ms = int((now - vision_started_at) * 1000) if vision_started_at is not None else 0
        provider = str(result_obj.get("provider_used") or "")
        err_list = errors if errors is not None else (result_obj.get("provider_errors") or [])
        log_fn = logger.warning if provider in {"MANUAL", "OCR_CATALOG"} else logger.info
        log_fn(
            "vision.identify provider=%s total_ms=%d ocr_ms=%d vision_ms=%d errors=%s",
            provider,
            total_ms,
            ocr_ms,
            vision_ms,
            [_sanitize_error_message(str(e))[:120] for e in err_list[:6]],
        )
        return result_obj

    last_gate: dict[str, Any] | None = (
        {
            "gate_decision": "ESCALATED_VISION",
            "local_confidence": 0.0,
            "escalation_reasons": ["USER_FORCED_AI"],
        }
        if force_vision_ai
        else None
    )

    # 1. Image hash cache hit (SHA-256 or close perceptual dHash)
    cached_hit = None if force_vision_ai else lookup_image_cache(workspace, images)
    if cached_hit and cached_hit.get("parsed_candidate"):
        cached_provider = cached_hit.get("provider_used")
        if _cached_ocr_text_hit_is_safe(cached_provider, cached_hit.get("parsed_candidate")):
            return _record_vision_success(
                workspace,
                "CACHE",
                {
                    "parsed": cached_hit["parsed_candidate"],
                    "raw": {"cached_from": cached_provider},
                },
                images,
                barcode_hint,
                intake_mode,
                warning="Identified instantly from local image cache (0 AI tokens).",
                cache_result=False,
            )
        logger.info(
            "Ignoring ungrounded OCR_TEXT image cache hit (provider=%s title=%s)",
            cached_provider,
            (cached_hit.get("parsed_candidate") or {}).get("title"),
        )

    # 2. Local RapidOCR + barcode/QR + Cert cache + Static reference catalog
    ocr_started_at = time.monotonic()
    ocr_budget = 2.5 if (client_ocr_text or "").strip() else 4.5
    ocr_deadline = min(deadline, ocr_started_at + ocr_budget)
    server_ocr_text = ""
    try:
        try:
            server_ocr_text = extract_text_from_images(images, deadline=ocr_deadline)
        except TypeError:
            server_ocr_text = extract_text_from_images(images)
    except Exception as exc:
        logger.debug("Pre-vision OCR pass skipped: %s", exc)
    ocr_ms = int((time.monotonic() - ocr_started_at) * 1000)

    ocr_text = _merge_ocr_texts(client_ocr_text, server_ocr_text)

    barcode_meta: dict[str, Any] = {}
    if extract_barcode_hint is not _DEFAULT_EXTRACT_BARCODE_HINT:
        if not barcode_hint:
            barcode_hint = extract_barcode_hint(images) or None
        if extract_barcode_payloads is not _DEFAULT_EXTRACT_BARCODE_PAYLOADS:
            try:
                barcode_meta = extract_barcode_payloads(images, context_hint=ocr_text) or {}
            except Exception as exc:
                logger.debug("Structured barcode decode skipped: %s", exc)
    else:
        try:
            barcode_meta = extract_barcode_payloads(images, context_hint=ocr_text) or {}
        except Exception as exc:
            logger.debug("Structured barcode decode skipped: %s", exc)
        if not barcode_hint and barcode_meta.get("cert_number"):
            barcode_hint = str(barcode_meta["cert_number"])

    hints: dict[str, Any] = {}
    if ocr_text.strip() or barcode_hint:
        hints = parse_ocr_numismatic_hints(ocr_text, barcode_hint=barcode_hint)
        if images and (hints.get("looks_like_slab") or hints.get("category") == "SLAB"):
            from .stickers import detect_slab_stickers

            img_stickers, img_cac = detect_slab_stickers(
                ocr_text,
                images=images,
                grading_service=str(hints.get("grading_service") or ""),
                category=str(hints.get("category") or ""),
            )
            if img_stickers:
                hints["slab_stickers"] = img_stickers
                if img_cac != "NONE" and hints.get("cac_sticker") in (None, "", "NONE"):
                    hints["cac_sticker"] = img_cac

    if barcode_hint and not barcode_meta.get("grading_service"):
        try:
            from .barcode_parser import parse_slab_barcode

            parsed_hint = parse_slab_barcode(barcode_hint, context_hint=ocr_text)
            if isinstance(parsed_hint, dict):
                if parsed_hint.get("grading_service") and not barcode_meta.get("grading_service"):
                    barcode_meta["grading_service"] = str(parsed_hint["grading_service"])
                if parsed_hint.get("cert_number") and not barcode_meta.get("cert_number"):
                    barcode_meta["cert_number"] = str(parsed_hint["cert_number"])
                if parsed_hint.get("grade") and not barcode_meta.get("grade"):
                    barcode_meta["grade"] = str(parsed_hint["grade"])
                if parsed_hint.get("verification_url") and not barcode_meta.get("verification_url"):
                    barcode_meta["verification_url"] = str(parsed_hint["verification_url"])
        except Exception as exc:
            logger.debug("Barcode hint parse skipped: %s", exc)

    if not barcode_hint and barcode_meta.get("cert_number"):
        barcode_hint = str(barcode_meta["cert_number"])

    if not hints and (
        barcode_hint or barcode_meta.get("serial_number") or barcode_meta.get("grading_service")
    ):
        try:
            hints = parse_ocr_numismatic_hints(ocr_text, barcode_hint=barcode_hint)
        except Exception as exc:
            logger.debug("Post-barcode hint parse skipped: %s", exc)
            hints = {}

    if barcode_meta:
        if barcode_meta.get("cert_number"):
            # Decoded barcode cert is checksummed and overrides any OCR regex guess.
            bc_cert = str(barcode_meta["cert_number"])
            hints["cert_number"] = bc_cert
            barcode_hint = bc_cert
            hints["has_usable_hints"] = True
        bc_svc = str(barcode_meta.get("grading_service") or "").strip().upper()
        if bc_svc and hints.get("grading_service") in (None, "", "NONE"):
            hints["grading_service"] = bc_svc
            hints["looks_like_slab"] = True
            hints["has_usable_hints"] = True
            if hints.get("category") in (None, "", "COIN"):
                if bc_svc in {"PSA", "BGS", "CGC", "SGC", "TAG"} and not hints.get("denomination"):
                    hints["category"] = "CARD"
                else:
                    hints["category"] = "SLAB"
        if barcode_meta.get("grade") and not hints.get("grade"):
            hints["grade"] = str(barcode_meta["grade"])
        if barcode_meta.get("verification_url") and (
            not hints.get("verification_url") or barcode_meta.get("cert_number")
        ):
            hints["verification_url"] = str(barcode_meta["verification_url"])
        if barcode_meta.get("serial_number") and not hints.get("serial_number"):
            hints["serial_number"] = str(barcode_meta["serial_number"])
            hints["has_usable_hints"] = True
        if barcode_meta.get("product_code"):
            hints["barcode_product_code"] = str(barcode_meta["product_code"])
        if barcode_meta.get("coa_url"):
            hints["coa_verification_url"] = str(barcode_meta["coa_url"])

    if hints.get("grading_service") not in (None, "", "NONE") and hints.get("cert_number"):
        cert_cached = lookup_cert_cache(hints["grading_service"], hints["cert_number"], workspace=workspace)
        if cert_cached:
            if cert_cached.get("title") and not hints.get("title"):
                hints["title"] = cert_cached["title"]
            if cert_cached.get("grade") and not hints.get("grade"):
                hints["grade"] = cert_cached["grade"]

    stage_a_checked: set[tuple[str, str]] = set()
    if identify_mode != "fast_local" and not force_vision_ai:
        cert_hit = _try_live_cert_identification(
            workspace=workspace,
            hints=hints,
            images=images,
            barcode_hint=barcode_hint,
            intake_mode=intake_mode,
            deadline=deadline,
            stage_a_checked=stage_a_checked,
        )
        if cert_hit is not None:
            return cert_hit

    incomplete_slab = bool(
        identify_mode != "fast_local"
        and hints.get("looks_like_slab")
        and (
            str(hints.get("grading_service") or "NONE").upper() == "NONE"
            or not str(hints.get("grade") or "").strip()
            or not str(hints.get("cert_number") or "").strip()
        )
    )

    best_local_candidate: dict[str, Any] | None = None
    static_match = match_static_reference(ocr_text, hints)
    if static_match and static_match.get("candidate"):
        merged_raw = dict(static_match["candidate"])
        specs = dict(static_match.get("specs") or {})
        for key in (
            "mintage",
            "mint_mark",
            "composition",
            "diameter_mm",
            "thickness_mm",
            "edge_type",
            "is_key_date",
            "variety_candidates",
            "varieties",
            "spot_checks",
            "catalog_numbers",
            "friedberg_number",
            "pick_number",
            "gross_weight_grams",
        ):
            if key in specs and specs.get(key) not in (None, "", [], {}):
                if key == "varieties" and "variety_candidates" not in merged_raw:
                    merged_raw["variety_candidates"] = specs.get(key)
                else:
                    merged_raw.setdefault(key, specs.get(key))
        if specs.get("variety_candidates") and not merged_raw.get("variety_candidates"):
            merged_raw["variety_candidates"] = specs["variety_candidates"]
        enriched = _enrich_candidate_from_catalog(
            _normalize_candidate(merged_raw, barcode_hint),
            workspace,
        )
        enriched["static_ref_key"] = static_match.get("key")
        enriched["specs"] = specs
        _enrich_preview_from_corpus(enriched, ocr_text, hints, specs)
        best_local_candidate = enriched
        local_conf = float(
            enriched.get("ai_confidence") or static_match.get("confidence") or 0.0
        )
        gate = evaluate_confidence_gate(
            local_confidence=local_conf,
            candidate=enriched,
            category=str(enriched.get("category") or "COIN"),
            force_vision_ai=force_vision_ai,
            allow_ai_escalation=allow_ai_escalation,
            incomplete_slab=incomplete_slab,
        )
        last_gate = gate
        if gate["should_short_circuit"]:
            return _record_vision_success(
                workspace,
                "LOCAL_CATALOG",
                {"parsed": enriched, "raw": {"ocr_text": ocr_text, "static_key": static_match.get("key")}},
                images,
                barcode_hint,
                intake_mode,
                warning="Identified locally via OCR + static collectible catalog (0 AI tokens).",
                gate_decision="LOCAL_PASS",
                local_confidence=gate["local_confidence"],
                escalation_reasons=[],
            )
        if gate["gate_decision"] == "DEFERRED_OFFLINE" and not force_vision_ai:
            return _record_vision_success(
                workspace,
                "LOCAL_CATALOG",
                {"parsed": enriched, "raw": {"ocr_text": ocr_text, "static_key": static_match.get("key")}},
                images,
                barcode_hint,
                intake_mode,
                warning="AI escalation deferred; review local match or escalate manually.",
                quota_deferred=True,
                cache_result=False,
                gate_decision="DEFERRED_OFFLINE",
                local_confidence=gate["local_confidence"],
                escalation_reasons=gate["escalation_reasons"],
            )

    # Global collection learnings + static packs before Vision AI (community / non-BYOK path)
    learned_set_key: str | None = None
    try:
        from apps.catalog.collection_learning import PROMOTE_MIN_CONFIDENCE, lookup_identity_from_learnings
        from apps.catalog.collection_models import CollectionPack
        from apps.catalog.reference_catalog import CATALOG_MATCHER_VERSION, _candidate_contradicts_ocr

        learned = lookup_identity_from_learnings(
            {
                "category": hints.get("category"),
                "series": hints.get("series") or hints.get("title"),
                "year": hints.get("year"),
                "mint_mark": hints.get("mint_mark"),
                "denomination": hints.get("denomination"),
                "card_number": hints.get("card_number"),
                "set_code": hints.get("set_code"),
            }
        )
        if learned and learned.get("set_key"):
            learned_set_key = learned["set_key"]
            has_grounded_identity = bool(
                hints.get("year")
                and (
                    hints.get("denomination")
                    or (hints.get("metal_type") not in (None, "", "NONE"))
                    or hints.get("card_number")
                )
            )
            if (
                not force_vision_ai
                and not incomplete_slab
                and float(learned.get("confidence") or 0.0) >= PROMOTE_MIN_CONFIDENCE
                and has_grounded_identity
            ):
                pack = CollectionPack.objects.filter(set_key=learned["set_key"]).first()
                learned_payload = dict(hints)
                learned_payload.update(
                    {
                        "title": (
                            hints.get("title")
                            or (pack.name if pack else learned.get("set_name"))
                            or learned["set_key"]
                        ),
                        "series": (pack.name if pack else None) or hints.get("series") or learned.get("set_name"),
                        "category": hints.get("category") or "COIN",
                        "ai_confidence": learned.get("confidence"),
                        "collection_set_key": learned["set_key"],
                        "catalog_matcher_version": CATALOG_MATCHER_VERSION,
                    }
                )
                candidate = _normalize_candidate(learned_payload, barcode_hint)
                if not _candidate_contradicts_ocr(
                    (ocr_text or "").upper(),
                    hints,
                    title=str(candidate.get("title") or ""),
                    series=str(candidate.get("series") or ""),
                    country=str(candidate.get("country") or ""),
                    denomination=str(candidate.get("denomination") or ""),
                    metal_type=str(candidate.get("metal_type") or "NONE"),
                    weight_value=candidate.get("weight_value"),
                ):
                    return _record_vision_success(
                        workspace,
                        "COLLECTION_LEARNING",
                        {"parsed": candidate, "raw": {"learning": learned, "ocr_text": ocr_text}},
                        images,
                        barcode_hint,
                        intake_mode,
                        warning="Identified via global collection learnings / static packs (0 AI tokens).",
                    )
    except Exception as exc:
        logger.debug("Collection learning lookup skipped: %s", exc)

    # Lazily prepare images for Vision/embeddings only after local/cert/catalog short-circuits.
    vision_images = _prepare_images_for_vision(images) if identify_mode != "fast_local" else []

    # Stage 2B: CPU ONNX visual embedding narrowing / short-circuit (0 LLM cost, tenant-safe)
    visual_hints: list[str] = []
    if identify_mode != "fast_local":
        try:
            from apps.vision.embeddings import (
                VISUAL_SHORT_CIRCUIT_MIN_MARGIN,
                VISUAL_SHORT_CIRCUIT_MIN_SIM,
                format_visual_hints,
                match_visual_embedding,
            )

            visual_match = match_visual_embedding(vision_images)
            visual_matches = list(visual_match.get("matches") or [])
            visual_hints = format_visual_hints(visual_matches)
            if (
                not force_vision_ai
                and not incomplete_slab
                and visual_matches
                and float(visual_match.get("top1_similarity") or 0.0) >= VISUAL_SHORT_CIRCUIT_MIN_SIM
                and float(visual_match.get("margin") or 0.0) >= VISUAL_SHORT_CIRCUIT_MIN_MARGIN
            ):
                top1 = visual_matches[0]
                merged_vis = dict(hints)
                merged_vis.update(
                    {
                        "category": merged_vis.get("category") or top1.get("category") or "COIN",
                        "series": merged_vis.get("series") or top1.get("series") or "",
                        "title": merged_vis.get("title") or top1.get("title") or "",
                        "ai_confidence": float(top1.get("similarity") or 0.0),
                        "visual_ref_key": top1.get("reference_key") or "",
                    }
                )
                enriched_vis = _enrich_candidate_from_catalog(
                    _normalize_candidate(merged_vis, barcode_hint, ocr_text=ocr_text),
                    workspace,
                )
                enriched_vis["visual_ref_key"] = top1.get("reference_key") or ""
                vis_gate = evaluate_confidence_gate(
                    local_confidence=float(top1.get("similarity") or 0.0),
                    candidate=enriched_vis,
                    category=str(enriched_vis.get("category") or "COIN"),
                    force_vision_ai=force_vision_ai,
                    allow_ai_escalation=allow_ai_escalation,
                    incomplete_slab=incomplete_slab,
                )
                if vis_gate["should_short_circuit"]:
                    return _record_vision_success(
                        workspace,
                        "VISUAL_EMBEDDING",
                        {"parsed": enriched_vis, "raw": {"visual_matches": visual_matches}},
                        images,
                        barcode_hint,
                        intake_mode,
                        warning="Identified locally via visual embedding index (0 AI tokens).",
                        gate_decision="LOCAL_PASS",
                        local_confidence=vis_gate["local_confidence"],
                        escalation_reasons=[],
                    )
                if vis_gate["gate_decision"] == "DEFERRED_OFFLINE":
                    best_local_candidate = best_local_candidate or enriched_vis
                    last_gate = vis_gate
        except Exception as exc:
            logger.debug("Visual embedding lookup skipped: %s", exc)

    if identify_mode == "fast_local":
        if hints.get("has_usable_hints"):
            return _record_vision_success(
                workspace,
                "OCR_LOCAL",
                {"parsed": hints, "raw": {"ocr_text": ocr_text}},
                images,
                barcode_hint,
                intake_mode,
                warning="Identified locally via OCR (Fast Bulk Mode, 0 AI tokens).",
                quota_deferred=True,
                cache_result=False,
            )
        fallback_candidate = _normalize_candidate({}, barcode_hint)
        job = IdentificationJob.objects.create(
            workspace=workspace,
            status=IdentificationJob.Status.MANUAL_FALLBACK,
            provider_used="MANUAL",
            parsed_candidate=fallback_candidate,
            error_message="Fast Bulk Mode: no local OCR/catalog match",
        )
        v_status, v_warnings = _run_image_verification(images, None, intake_mode)
        return {
            "job_id": str(job.id),
            "provider_used": "MANUAL",
            "candidate": fallback_candidate,
            "warning": "Fast Bulk Mode: saved with basic details; AI enrichment queued.",
            "verification_status": v_status,
            "verification_warnings": v_warnings,
            "quota_deferred": True,
        }

    # Pre-Vision image focus / blur guard: avoid sending pure out-of-focus bokeh
    # to Vision AI (which causes hallucinated coin identities on blurry capsules).
    any_severely_blurry = False
    all_severely_blurry = False
    precomputed_quality: list[dict[str, Any]] | None = None
    if images:
        from apps.catalog.image_processing import analyze_image_quality_and_forensics

        blur_flags: list[bool] = []
        collected_quality: list[dict[str, Any]] = []
        quality_complete = True
        for raw_img, _ in images:
            try:
                q_res = analyze_image_quality_and_forensics(raw_img, mode=intake_mode)
                collected_quality.append(q_res)
                blur_flags.append(bool((q_res.get("metrics") or {}).get("is_severely_blurry")))
            except Exception:
                quality_complete = False
                blur_flags.append(False)
        if quality_complete and len(collected_quality) == len(images):
            precomputed_quality = collected_quality
        any_severely_blurry = any(blur_flags)
        all_severely_blurry = bool(blur_flags) and all(blur_flags)

    ocr_alnum_len = len(re.sub(r"[^A-Za-z0-9]", "", ocr_text or ""))
    has_cert_or_barcode = bool(barcode_hint or hints.get("cert_number"))
    if all_severely_blurry and ocr_alnum_len < 15 and not has_cert_or_barcode:
        fallback_candidate = _normalize_candidate({}, barcode_hint, ocr_text=ocr_text)
        job = IdentificationJob.objects.create(
            workspace=workspace,
            status=IdentificationJob.Status.MANUAL_FALLBACK,
            provider_used="MANUAL",
            parsed_candidate=fallback_candidate,
            error_message="Images failed interior focus/blur check prior to Vision AI",
        )
        v_status, v_warnings = _invoke_image_verification(
            images, None, intake_mode, precomputed_quality=precomputed_quality
        )
        return _log_identify_timing(
            {
                "job_id": str(job.id),
                "provider_used": "MANUAL",
                "candidate": fallback_candidate,
                "warning": (
                    "Photos are too blurry to read coin details reliably. "
                    "Move the camera slightly farther back (or let focus lock) and retake."
                ),
                "verification_status": v_status,
                "verification_warnings": v_warnings,
                "quota_deferred": False,
            }
        )

    prompt = IDENTIFICATION_PROMPT
    if barcode_hint:
        prompt += f"\nDetected slab barcode/QR hint: {barcode_hint}\n"
    if hints.get("barcode_product_code"):
        prompt += f"\nDetected packaging UPC/EAN barcode: {hints['barcode_product_code']}\n"
    if hints.get("coa_verification_url"):
        prompt += f"\nDetected COA verification URL: {hints['coa_verification_url']}\n"
    if learned_set_key:
        prompt += f"\nHint: collection learning candidate set_key={learned_set_key} (verify visually).\n"
    from apps.vision.grounding import format_candidates_context, retrieve_corpus_candidates

    grounded_candidates = retrieve_corpus_candidates(
        ocr_text=ocr_text,
        hints=hints,
        category=str(static_match.get("category") or "") if isinstance(static_match, dict) else "",
    )
    cand_block = format_candidates_context(grounded_candidates)
    if cand_block:
        prompt += "\n" + cand_block
    rag_facts = _build_corpus_rag_context(ocr_text, hints, static_match)
    if rag_facts:
        prompt += "\nLocal reference hints (verify visually against photo):\n" + "\n".join(f"- {f}" for f in rag_facts) + "\n"
    if visual_hints:
        prompt += (
            "\nVisual similarity hints (verify visually against photo):\n"
            + "\n".join(f"- {h}" for h in visual_hints)
            + "\n"
        )

    gemini_key = _get_secret(workspace, ProviderCredential.Provider.GEMINI)
    openai_key = _get_secret(workspace, ProviderCredential.Provider.OPENAI_API_KEY)
    anthropic_key = _get_secret(workspace, ProviderCredential.Provider.ANTHROPIC_API_KEY)
    groq_key = _get_secret(workspace, ProviderCredential.Provider.GROQ_API_KEY)
    openrouter_key = _get_secret(workspace, ProviderCredential.Provider.OPENROUTER_API_KEY)
    ollama_url = _get_secret(workspace, ProviderCredential.Provider.OLLAMA_URL)
    ollama_model = (
        _get_secret(workspace, ProviderCredential.Provider.OLLAMA_MODEL) or "qwen3-vl:8b"
    )

    provider_errors: list[str] = []
    # Stay safely under Gunicorn's 60s worker timeout in production
    ollama_failed = False
    gemini_quota_hit = False
    ocr_text_attempted = False
    ocr_text_llm_tried = False
    ocr_catalog_fallback: dict[str, Any] | None = None

    has_cloud_byok = bool(gemini_key or openai_key or anthropic_key or groq_key or openrouter_key)

    # 3. Text-only LLM tier when OCR extracted rich text (avoids sending image tokens)
    if (
        not force_vision_ai
        and allow_ai_escalation
        and (deadline - time.monotonic()) > 14.0
        and len(ocr_text.strip()) >= 25
        and hints.get("has_usable_hints")
    ):
        ocr_text_llm_tried = True
        ocr_text_res = _attempt_ocr_fallback(
            workspace=workspace,
            images=images,
            vision_images=vision_images,
            barcode_hint=barcode_hint,
            intake_mode=intake_mode,
            gemini_key=gemini_key,
            groq_key=groq_key,
            openrouter_key=openrouter_key,
            ollama_url=ollama_url,
            ollama_model=ollama_model,
            provider_errors=provider_errors,
            skip_ollama_text=has_cloud_byok,
            skip_gemini=_is_gemini_in_cooldown(workspace),
            deadline=deadline,
            precomputed_ocr_text=ocr_text,
            precomputed_hints=hints,
            openai_key=openai_key,
            anthropic_key=anthropic_key,
            require_text_llm=True,
            precomputed_candidates=grounded_candidates,
            text_llm_budget_seconds=7.0,
            precomputed_quality=precomputed_quality,
        )
        if ocr_text_res is not None and ocr_text_res.get("provider_used") == "OCR_CATALOG":
            ocr_catalog_fallback = ocr_text_res
        elif ocr_text_res is not None and ocr_text_res.get("provider_used") == "OCR_TEXT":
            ocr_text_attempted = True
            if (ocr_text_res.get("candidate", {}).get("title") or "").strip():
                ocr_ai_conf = (ocr_text_res.get("candidate") or {}).get("ai_confidence")
                if not is_ocr_text_confident(ocr_ai_conf):
                    provider_errors.append(
                        "OCR_TEXT: confidence below 0.70; escalating to Vision"
                    )
                elif _ocr_text_candidate_is_grounded(ocr_text, hints, ocr_text_res.get("candidate")):
                    confirmed_cand = _confirm_slab_candidate_with_authority(
                        ocr_text_res["candidate"],
                        workspace=workspace,
                        deadline=deadline,
                        stage_a_checked=stage_a_checked,
                    )
                    ocr_text_res["candidate"] = confirmed_cand
                    ocr_text_res["cert_verification_status"] = str(confirmed_cand.get("cert_verification_status") or "")
                    ocr_text_res["cert_verification_source"] = str(confirmed_cand.get("cert_verification_source") or "")
                    ocr_text_res["cert_verification_url"] = str(
                        confirmed_cand.get("cert_verification_url") or confirmed_cand.get("verification_url") or ""
                    )
                    ocr_text_res["cert_warnings"] = list(confirmed_cand.get("cert_warnings") or [])
                    ocr_text_res["gate_decision"] = "ESCALATED_TEXT_LLM"
                    ocr_text_res["local_confidence"] = (
                        (last_gate or {}).get("local_confidence")
                        if last_gate
                        else round(float(ocr_ai_conf or 0.0), 4)
                    )
                    ocr_text_res["escalation_reasons"] = list((last_gate or {}).get("escalation_reasons") or [])
                    try:
                        from apps.vision.cache import store_image_cache

                        store_image_cache(workspace, images, "OCR_TEXT", ocr_text_res["candidate"])
                    except Exception as exc:
                        logger.debug("Skipped OCR text image cache store: %s", exc)
                    ocr_text_res["warning"] = "Identified via OCR + text-only LLM (zero image tokens)."
                    return _log_identify_timing(ocr_text_res, provider_errors)
                else:
                    provider_errors.append(
                        "OCR_TEXT: rejected ungrounded candidate; escalating to Vision"
                    )
                    logger.info(
                        "OCR_TEXT grounding failed for title=%s; continuing to Vision",
                        (ocr_text_res.get("candidate") or {}).get("title"),
                    )

    if not allow_ai_escalation and not force_vision_ai:
        deferred_cand = _normalize_candidate(
            best_local_candidate or hints or {},
            barcode_hint,
            ocr_text=ocr_text,
        )
        gate_reasons = list((last_gate or {}).get("escalation_reasons") or ["LOW_CONFIDENCE"])
        job = IdentificationJob.objects.create(
            workspace=workspace,
            status=IdentificationJob.Status.MANUAL_FALLBACK,
            provider_used="LOCAL_CATALOG" if best_local_candidate else "MANUAL",
            parsed_candidate=deferred_cand,
            error_message="AI escalation disabled by caller (DEFERRED_OFFLINE)",
        )
        v_status, v_warnings = _run_image_verification(images, deferred_cand, intake_mode)
        return {
            "job_id": str(job.id),
            "provider_used": "LOCAL_CATALOG" if best_local_candidate else "MANUAL",
            "candidate": deferred_cand,
            "warning": "AI escalation deferred by user setting; review fields or tap Escalate to Vision AI anyway.",
            "verification_status": v_status,
            "verification_warnings": v_warnings,
            "quota_deferred": True,
            "gate_decision": "DEFERRED_OFFLINE",
            "local_confidence": (last_gate or {}).get("local_confidence", 0.0),
            "escalation_reasons": gate_reasons,
        }

    # 4. Compact composite Vision AI escalation
    vision_started_at = time.monotonic()
    if ocr_text and ocr_text.strip():
        prompt += f"\nLocal OCR text extracted from the image(s) (verify visually, may be partial):\n{ocr_text.strip()[:1200]}\n"
    compact_vision_images = _build_vision_composite(vision_images, max_side=1600)

    has_byok = bool(
        gemini_key or openai_key or anthropic_key or groq_key or openrouter_key or ollama_url
    )
    if not has_byok:
        # Stage 2C: unmetered self-hosted Platform Ollama VLM before metered cloud Gemini
        platform_ollama_hit = _identify_with_platform_ollama(
            workspace=workspace,
            images=images,
            prompt=prompt,
            barcode_hint=barcode_hint,
            intake_mode=intake_mode,
            deadline=deadline,
            provider_errors=provider_errors,
            cache_result=not any_severely_blurry,
            ocr_text=ocr_text,
            ocr_hints=hints,
            stage_a_checked=stage_a_checked,
            vision_images=vision_images,
            precomputed_quality=precomputed_quality,
        )
        if platform_ollama_hit is not None:
            return _log_identify_timing(platform_ollama_hit, provider_errors)
        # Stage 2A: metered cloud Platform Gemini strictly as last-resort platform VLM
        platform_hit = _identify_with_platform_gemini(
            workspace=workspace,
            images=images,
            compact_vision_images=compact_vision_images,
            prompt=prompt,
            barcode_hint=barcode_hint,
            intake_mode=intake_mode,
            deadline=deadline,
            provider_errors=provider_errors,
            cache_result=not any_severely_blurry,
            ocr_text=ocr_text,
            stage_a_checked=stage_a_checked,
            precomputed_quality=precomputed_quality,
        )
        if platform_hit is not None:
            return _log_identify_timing(platform_hit, provider_errors)

    if gemini_key:
        if _is_gemini_in_cooldown(workspace):
            gemini_quota_hit = True
            provider_errors.append("Gemini: Skipped (429 quota cooldown active)")
        else:
            try:
                remaining = deadline - time.monotonic()
                res = _call_gemini_vision(
                    compact_vision_images,
                    gemini_key,
                    prompt,
                    timeout=min(25.0, max(5.0, remaining)),
                )
                return _log_identify_timing(
                    _record_vision_success(
                        workspace,
                        "GEMINI",
                        res,
                        images,
                        barcode_hint,
                        intake_mode,
                        cache_result=not any_severely_blurry,
                        ocr_text=ocr_text,
                        deadline=deadline,
                        stage_a_checked=stage_a_checked,
                        precomputed_quality=precomputed_quality,
                    ),
                    provider_errors,
                )
            except Exception as exc:
                err_msg = _sanitize_error_message(str(exc))
                gemini_quota_hit = _is_quota_error(err_msg)
                if gemini_quota_hit:
                    _mark_gemini_cooldown(workspace)
                logger.warning("Gemini vision failed, checking fallback providers: %s", err_msg)
                provider_errors.append(f"Gemini: {err_msg}")

    if openai_key:
        if _is_provider_in_cooldown("openai", workspace):
            provider_errors.append("OpenAI: Skipped (429 quota cooldown active)")
        elif deadline - time.monotonic() >= 3.0:
            openai_models = (OPENAI_VISION_MODEL,) + tuple(
                m for m in OPENAI_VISION_MODELS if m != OPENAI_VISION_MODEL
            )
            err_msg = ""
            for idx, o_model in enumerate(openai_models):
                remaining = deadline - time.monotonic()
                if remaining < 3.0:
                    break
                is_last = idx >= len(openai_models) - 1
                try:
                    res = _call_openai_compat_chat(
                        OPENAI_CHAT_URL,
                        openai_key,
                        o_model,
                        prompt,
                        images=compact_vision_images,
                        timeout=min(22.0 if is_last else 15.0, remaining),
                    )
                    return _log_identify_timing(
                        _record_vision_success(
                            workspace,
                            "OPENAI",
                            res,
                            images,
                            barcode_hint,
                            intake_mode,
                            cache_result=not any_severely_blurry,
                            ocr_text=ocr_text,
                            deadline=deadline,
                            stage_a_checked=stage_a_checked,
                            precomputed_quality=precomputed_quality,
                        ),
                        provider_errors,
                    )
                except Exception as exc:
                    err_msg = _sanitize_error_message(str(exc))
                    logger.warning("OpenAI vision model %s failed: %s", o_model, err_msg)
                    if _is_quota_error(err_msg):
                        _mark_provider_cooldown("openai", workspace)
                        break
            if err_msg:
                provider_errors.append(f"OpenAI: {err_msg}")

    if anthropic_key:
        if _is_provider_in_cooldown("claude", workspace):
            provider_errors.append("Claude: Skipped (429 quota cooldown active)")
        elif deadline - time.monotonic() >= 3.0:
            claude_models = (ANTHROPIC_VISION_MODEL,) + tuple(
                m for m in ANTHROPIC_VISION_MODELS if m != ANTHROPIC_VISION_MODEL
            )
            err_msg = ""
            for idx, c_model in enumerate(claude_models):
                remaining = deadline - time.monotonic()
                if remaining < 3.0:
                    break
                is_last = idx >= len(claude_models) - 1
                try:
                    res = _call_anthropic_messages(
                        anthropic_key,
                        c_model,
                        prompt,
                        images=compact_vision_images,
                        timeout=min(22.0 if is_last else 15.0, remaining),
                    )
                    return _log_identify_timing(
                        _record_vision_success(
                            workspace,
                            "CLAUDE",
                            res,
                            images,
                            barcode_hint,
                            intake_mode,
                            cache_result=not any_severely_blurry,
                            ocr_text=ocr_text,
                            deadline=deadline,
                            stage_a_checked=stage_a_checked,
                            precomputed_quality=precomputed_quality,
                        ),
                        provider_errors,
                    )
                except Exception as exc:
                    err_msg = _sanitize_error_message(str(exc))
                    logger.warning("Claude vision model %s failed: %s", c_model, err_msg)
                    if _is_quota_error(err_msg):
                        _mark_provider_cooldown("claude", workspace)
                        break
            if err_msg:
                provider_errors.append(f"Claude: {err_msg}")

    if groq_key:
        if _is_provider_in_cooldown("groq", workspace):
            provider_errors.append("Groq: Skipped (429 quota cooldown active)")
        elif deadline - time.monotonic() >= 3.0:
            groq_models = (
                (GROQ_VISION_MODEL,) + tuple(m for m in GROQ_VISION_MODELS if m != GROQ_VISION_MODEL)
                if GROQ_VISION_MODEL in GROQ_VISION_MODELS
                else (GROQ_VISION_MODEL,) + GROQ_VISION_MODELS
            )
            err_msg = ""
            for idx, g_model in enumerate(groq_models):
                remaining = deadline - time.monotonic()
                if remaining < 3.0:
                    break
                is_last = idx >= len(groq_models) - 1
                try:
                    res = _call_openai_compat_chat(
                        GROQ_CHAT_URL,
                        groq_key,
                        g_model,
                        prompt,
                        images=compact_vision_images,
                        timeout=min(22.0 if is_last else 15.0, remaining),
                    )
                    return _log_identify_timing(
                        _record_vision_success(
                            workspace,
                            "GROQ",
                            res,
                            images,
                            barcode_hint,
                            intake_mode,
                            cache_result=not any_severely_blurry,
                            ocr_text=ocr_text,
                            deadline=deadline,
                            stage_a_checked=stage_a_checked,
                            precomputed_quality=precomputed_quality,
                        ),
                        provider_errors,
                    )
                except Exception as exc:
                    err_msg = _sanitize_error_message(str(exc))
                    logger.warning("Groq vision model %s failed: %s", g_model, err_msg)
                    if _is_quota_error(err_msg):
                        _mark_provider_cooldown("groq", workspace)
                        break
            if err_msg:
                provider_errors.append(f"Groq: {err_msg}")

    if openrouter_key:
        if _is_provider_in_cooldown("openrouter", workspace):
            provider_errors.append("OpenRouter: Skipped (429 quota cooldown active)")
        elif deadline - time.monotonic() >= 3.0:
            openrouter_models = (
                (OPENROUTER_VISION_MODEL,)
                + tuple(m for m in OPENROUTER_VISION_MODELS if m != OPENROUTER_VISION_MODEL)
                if OPENROUTER_VISION_MODEL in OPENROUTER_VISION_MODELS
                else (OPENROUTER_VISION_MODEL,) + OPENROUTER_VISION_MODELS
            )
            err_msg = ""
            attempted_models = 0
            quota_failures = 0
            for idx, o_model in enumerate(openrouter_models):
                if _is_provider_in_cooldown(f"openrouter:{o_model}", workspace):
                    quota_failures += 1
                    continue
                remaining = deadline - time.monotonic()
                if remaining < 3.0:
                    break
                is_last = idx >= len(openrouter_models) - 1
                attempted_models += 1
                try:
                    res = _call_openai_compat_chat(
                        OPENROUTER_CHAT_URL,
                        openrouter_key,
                        o_model,
                        prompt,
                        images=compact_vision_images,
                        extra_headers={"HTTP-Referer": "https://stackerstash.com", "X-Title": "Stacker Stash"},
                        timeout=min(22.0 if is_last else 15.0, remaining),
                    )
                    return _log_identify_timing(
                        _record_vision_success(
                            workspace,
                            "OPENROUTER",
                            res,
                            images,
                            barcode_hint,
                            intake_mode,
                            cache_result=not any_severely_blurry,
                            ocr_text=ocr_text,
                            deadline=deadline,
                            stage_a_checked=stage_a_checked,
                            precomputed_quality=precomputed_quality,
                        ),
                        provider_errors,
                    )
                except Exception as exc:
                    err_msg = _sanitize_error_message(str(exc))
                    logger.warning("OpenRouter vision model %s failed: %s", o_model, err_msg)
                    if _is_quota_error(err_msg):
                        quota_failures += 1
                        _mark_provider_cooldown(f"openrouter:{o_model}", workspace)
                        continue
            if openrouter_models and quota_failures >= len(openrouter_models):
                _mark_provider_cooldown("openrouter", workspace)
                if not err_msg:
                    err_msg = "Skipped (429 quota cooldown active)"
            if err_msg or attempted_models == 0:
                provider_errors.append(
                    f"OpenRouter: {err_msg or 'Skipped (all models in cooldown or time budget exhausted)'}"
                )

    if ollama_url:
        remaining = deadline - time.monotonic()
        if remaining < 5.0:
            ollama_failed = True
            logger.warning("Skipping Ollama vision fallback: request time budget exhausted")
            provider_errors.append("Ollama: Skipped (request time budget exhausted)")
        else:
            try:
                ollama_images = _build_vision_composite(vision_images, max_side=1280)
                res = _call_ollama_vision(
                    ollama_images,
                    ollama_url,
                    ollama_model,
                    _build_ollama_prompt(prompt),
                    timeout=min(25.0, remaining),
                )
                if deadline - time.monotonic() >= 6.0:
                    try:
                        ocr_text = _merge_ocr_texts(ocr_text, extract_text_from_images(ollama_images))
                        if ocr_text.strip():
                            ocr_hints = parse_ocr_numismatic_hints(
                                ocr_text, barcode_hint=barcode_hint
                            )
                            if ocr_hints.get("has_usable_hints"):
                                res["parsed"] = _merge_ocr_hints_into_parsed(
                                    res["parsed"], ocr_hints
                                )
                    except Exception as ocr_exc:
                        logger.debug("Post-Ollama OCR enrichment skipped: %s", ocr_exc)
                warn = (
                    "Gemini quota exceeded (429); identified basic details with Ollama + OCR and queued for full Gemini upgrade when quota returns."
                    if gemini_quota_hit
                    else None
                )
                return _log_identify_timing(
                    _record_vision_success(
                        workspace,
                        "OLLAMA",
                        res,
                        images,
                        barcode_hint,
                        intake_mode,
                        warning=warn,
                        quota_deferred=gemini_quota_hit,
                        cache_result=not any_severely_blurry,
                        ocr_text=ocr_text,
                        deadline=deadline,
                        stage_a_checked=stage_a_checked,
                        precomputed_quality=precomputed_quality,
                    ),
                    provider_errors,
                )
            except Exception as exc:
                ollama_failed = True
                err_msg = _sanitize_error_message(str(exc))
                logger.warning("Ollama vision failed: %s", err_msg)
                provider_errors.append(f"Ollama: {err_msg}")

    def _build_local_catalog_fallback() -> dict[str, Any]:
        local_cand = _normalize_candidate(best_local_candidate or {}, barcode_hint, ocr_text=ocr_text)
        for meta_key in ("specs", "variety_candidates", "spot_checks", "static_ref_key"):
            if best_local_candidate and meta_key in best_local_candidate and meta_key not in local_cand:
                local_cand[meta_key] = best_local_candidate[meta_key]
        local_job = IdentificationJob.objects.create(
            workspace=workspace,
            status=IdentificationJob.Status.SUCCEEDED,
            provider_used="OCR_CATALOG",
            parsed_candidate=local_cand,
            raw_response={
                "ocr_text": ocr_text,
                "static_ref_key": (best_local_candidate or {}).get("static_ref_key"),
            },
        )
        v_status, v_warnings = _invoke_image_verification(
            images, local_cand, intake_mode, precomputed_quality=precomputed_quality
        )
        warn_msg = _sanitize_identify_user_warning(
            "Vision AI unavailable; pre-filled using local catalog fallback (OCR_CATALOG).",
            provider_errors,
        )
        return _log_identify_timing(
            {
                "job_id": str(local_job.id),
                "provider_used": "OCR_CATALOG",
                "candidate": local_cand,
                "warning": warn_msg,
                "provider_errors": list(provider_errors),
                "verification_status": v_status,
                "verification_warnings": v_warnings,
                "quota_deferred": any(_is_quota_error(e) for e in provider_errors),
            },
            provider_errors,
        )

    has_precomputed_ocr = bool(ocr_text.strip() and hints.get("has_usable_hints"))
    if not force_vision_ai and ocr_catalog_fallback is not None:
        ocr_catalog_fallback["provider_errors"] = list(provider_errors)
        ocr_catalog_fallback["quota_deferred"] = bool(
            gemini_quota_hit or any(_is_quota_error(e) for e in provider_errors)
        )
        ocr_catalog_fallback["warning"] = _sanitize_identify_user_warning(
            "Vision AI unavailable; pre-filled using local OCR fallback (OCR_CATALOG).",
            provider_errors,
        )
        return _log_identify_timing(ocr_catalog_fallback, provider_errors)
    elif not force_vision_ai and not ocr_text_attempted and (
        has_precomputed_ocr or deadline - time.monotonic() >= 12.0
    ):
        ocr_result = _attempt_ocr_fallback(
            workspace=workspace,
            images=images,
            vision_images=vision_images,
            barcode_hint=barcode_hint,
            intake_mode=intake_mode,
            gemini_key=gemini_key,
            groq_key=groq_key,
            openrouter_key=openrouter_key,
            ollama_url=ollama_url,
            ollama_model=ollama_model,
            provider_errors=provider_errors,
            skip_ollama_text=ollama_failed or (deadline - time.monotonic() < 5.0),
            skip_gemini=gemini_quota_hit or _is_gemini_in_cooldown(workspace),
            deadline=deadline,
            precomputed_ocr_text=ocr_text or None,
            precomputed_hints=hints if hints.get("has_usable_hints") else None,
            openai_key=openai_key,
            anthropic_key=anthropic_key,
            skip_text_llm=ocr_text_llm_tried or (deadline - time.monotonic() < 8.0),
            precomputed_candidates=grounded_candidates,
            precomputed_quality=precomputed_quality,
        )
        if ocr_result is not None:
            if (
                best_local_candidate is not None
                and ocr_result.get("provider_used") == "OCR_CATALOG"
            ):
                merged_cand = dict(ocr_result.get("candidate") or {})
                for key in (
                    "title",
                    "series",
                    "country",
                    "denomination",
                    "metal_type",
                    "weight_value",
                    "weight_unit",
                    "purity",
                    "specs",
                    "variety_candidates",
                    "spot_checks",
                    "static_ref_key",
                ):
                    cur = merged_cand.get(key)
                    local_val = best_local_candidate.get(key)
                    is_empty = (
                        cur in (None, "", [], {})
                        or (key == "metal_type" and str(cur).upper() == "NONE")
                        or (key == "weight_value" and str(cur) in {"0", "0.0", "0.00"})
                    )
                    if is_empty and local_val not in (None, "", [], {}):
                        merged_cand[key] = local_val
                ocr_result["candidate"] = merged_cand
            if ocr_result.get("provider_used") == "OCR_TEXT" and not _ocr_text_candidate_is_grounded(
                ocr_text, hints, ocr_result.get("candidate")
            ):
                # Last-resort: keep OCR hints only — strip fabricated bullion/medal claims.
                safe_cand = _normalize_candidate(hints, barcode_hint)
                metal = str(safe_cand.get("metal_type") or "NONE").upper()
                if metal in _BULLION_METALS and not _METAL_OCR_RE.search((ocr_text or "").upper()):
                    safe_cand["metal_type"] = "NONE"
                    safe_cand["purity"] = 0
                    safe_cand["weight_value"] = 0
                if "MEDAL" in str(safe_cand.get("title") or "").upper() and not _METAL_OCR_RE.search(
                    (ocr_text or "").upper()
                ):
                    safe_cand["title"] = str(hints.get("title") or safe_cand.get("year") or "Unknown item")
                ocr_result["candidate"] = safe_cand
                ocr_result["warning"] = (
                    (ocr_result.get("warning") or "")
                    + " Ungrounded text-only bullion/medal claims were cleared; verify manually."
                ).strip()
                provider_errors.append("OCR_TEXT: cleared ungrounded bullion/medal claims")
            return _log_identify_timing(ocr_result, provider_errors)
        if best_local_candidate is not None:
            return _build_local_catalog_fallback()
    elif not force_vision_ai and best_local_candidate is not None:
        return _build_local_catalog_fallback()
    else:
        provider_errors.append("OCR fallback skipped: request deadline near Gunicorn timeout")

    fallback_candidate = _normalize_candidate({}, barcode_hint)
    combined_error = "; ".join(provider_errors)
    job = IdentificationJob.objects.create(
        workspace=workspace,
        status=IdentificationJob.Status.MANUAL_FALLBACK,
        provider_used="MANUAL",
        parsed_candidate=fallback_candidate,
        error_message=combined_error,
    )
    verification_status, verification_warnings = _invoke_image_verification(
        images, None, intake_mode, precomputed_quality=precomputed_quality
    )
    warning_msg = _sanitize_identify_user_warning(
        "No AI vision provider succeeded. Complete item details manually or configure Gemini/OpenAI/Claude/Groq/OpenRouter/Ollama in Settings.",
        provider_errors or ([combined_error] if combined_error else None),
    )
    return _log_identify_timing(
        {
            "job_id": str(job.id),
            "provider_used": "MANUAL",
            "candidate": fallback_candidate,
            "warning": warning_msg,
            "provider_errors": provider_errors,
            "verification_status": verification_status,
            "verification_warnings": verification_warnings,
            "quota_deferred": gemini_quota_hit,
        },
        provider_errors,
    )


def _collect_item_photo_b64(
    item: CollectionItem, limit: int = 3, max_dimension: int = 1024
) -> list[tuple[str, str]]:
    """Return up to `limit` downscaled (mime_type, base64_data) tuples prioritizing OBVERSE, REVERSE, SLAB."""
    priority = {"OBVERSE": 0, "REVERSE": 1, "SLAB": 2, "DETAIL": 3, "OTHER": 4}
    photos = sorted(
        list(item.photos.all()),
        key=lambda p: (priority.get(p.label, 9), p.sort_order),
    )
    raw_images: list[tuple[bytes, str]] = []
    for photo in photos:
        if len(raw_images) >= limit:
            break
        try:
            with photo.image.open("rb") as f:
                raw = f.read()
            if not raw:
                continue
            name = (photo.image.name or "").lower()
            mime = _infer_image_mime(
                raw,
                "image/png" if name.endswith(".png") else "image/webp" if name.endswith(".webp") else "image/jpeg",
            )
            raw_images.append((raw, mime))
        except Exception as exc:
            logger.debug("Skipping unreadable photo %s for item %s: %s", photo.id, item.id, exc)
    if not raw_images:
        return []
    prepared = _prepare_images_for_vision(raw_images, max_dimension=max_dimension)
    return [(mime, base64.b64encode(img_bytes).decode("ascii")) for img_bytes, mime in prepared]


def extract_grounding_market_comps(
    grounded_sources: list[dict[str, str]], text_context: str = ""
) -> dict[str, Any] | None:
    """Extract structured sold and active asking quotes from Gemini Search Grounding citations."""
    if not grounded_sources and not text_context:
        return None

    sold_prices: list[Decimal] = []
    ask_prices: list[Decimal] = []

    price_pattern = re.compile(
        r"(?:\$|USD\s*)([0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]{2})?|[0-9]+(?:\.[0-9]{2})?)"
    )

    for src in grounded_sources or []:
        title = src.get("title", "")
        uri = src.get("uri", "")
        combined = f"{title} {uri}".lower()
        is_sold = any(w in combined for w in ["sold", "realized", "auction-result", "ended", "completed"])

        for match in price_pattern.finditer(title):
            raw_val = match.group(1).replace(",", "")
            val = Decimal(raw_val)
            if Decimal("1.00") <= val <= Decimal("500000.00"):
                if is_sold:
                    sold_prices.append(val)
                else:
                    ask_prices.append(val)

    if not sold_prices and not ask_prices and text_context:
        for line in text_context.splitlines():
            line_lower = line.lower()
            if any(term in line_lower for term in ["sold", "sale", "price", "ebay", "auction", "heritage", "comps"]):
                is_sold = any(w in line_lower for w in ["sold", "realized", "cleared", "ended"])
                for match in price_pattern.finditer(line):
                    raw_val = match.group(1).replace(",", "")
                    val = Decimal(raw_val)
                    if Decimal("1.00") <= val <= Decimal("500000.00"):
                        if is_sold:
                            sold_prices.append(val)
                        else:
                            ask_prices.append(val)

    all_prices = sold_prices + ask_prices
    if not all_prices:
        return None

    from apps.valuation.providers import _trim_outliers

    trimmed_all = _trim_outliers(all_prices) if len(all_prices) >= 4 else all_prices

    trimmed_sold = [p for p in sold_prices if p in trimmed_all]
    trimmed_ask = [p for p in ask_prices if p in trimmed_all]

    med_val = Decimal(str(median([float(p) for p in trimmed_all]))).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    low_val = min(trimmed_all).quantize(Decimal("0.01"))
    high_val = max(trimmed_all).quantize(Decimal("0.01"))

    is_blended = bool(trimmed_sold and trimmed_ask)
    is_ask = bool(trimmed_ask and not trimmed_sold)

    sold_data = None
    if trimmed_sold:
        sold_med = Decimal(str(median([float(p) for p in trimmed_sold]))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        sold_data = {
            "count": len(trimmed_sold),
            "low": min(trimmed_sold).quantize(Decimal("0.01")),
            "high": max(trimmed_sold).quantize(Decimal("0.01")),
            "median": sold_med,
        }

    ask_data = None
    if trimmed_ask:
        ask_mean = (sum(trimmed_ask) / Decimal(str(len(trimmed_ask)))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        ask_data = {
            "count": len(trimmed_ask),
            "low": min(trimmed_ask).quantize(Decimal("0.01")),
            "high": max(trimmed_ask).quantize(Decimal("0.01")),
            "mean": ask_mean,
        }

    return {
        "source": "SEARCH_GROUNDING",
        "is_blended": is_blended,
        "is_ask": is_ask,
        "value": med_val,
        "median": med_val,
        "low": low_val,
        "high": high_val,
        "count": len(trimmed_all),
        "sold": sold_data,
        "active_ask": ask_data,
        "raw": {
            "sample_count": len(trimmed_all),
            "is_blended": is_blended,
            "tier": "SEARCH_GROUNDING",
            "prices": [str(p) for p in trimmed_all[:10]],
        },
    }


def _resolve_grounding_status(
    *,
    grounding_enabled: bool,
    use_grounding: bool,
    grounded_sources: list[dict[str, str]],
    grounded_comps: dict[str, Any] | None,
) -> str:
    if not grounding_enabled:
        return "DISABLED"
    if not use_grounding:
        return "FALLBACK"
    if grounded_sources or grounded_comps is not None:
        return "OK"
    return "NO_CITATIONS"


def _normalize_ai_appraisal(
    parsed: dict[str, Any],
    photo_inspected: bool,
    is_raw_gradeable: bool = False,
    grounded_sources: list[dict[str, str]] | None = None,
    raw_text: str = "",
    grounding_status: str = "DISABLED",
) -> tuple[Decimal | None, dict[str, Any]]:
    raw_mid = parsed.get("mid_usd") or parsed.get("estimated_value_usd") or 0
    try:
        mid_val = Decimal(str(raw_mid)).quantize(Decimal("0.01"))
    except Exception:
        mid_val = Decimal("0.00")
    if mid_val <= Decimal("0.00"):
        return None, {}

    def _dec_or_none(val: Any) -> Decimal | None:
        if val is None or val == "":
            return None
        try:
            d = Decimal(str(val)).quantize(Decimal("0.01"))
            return d if d.is_finite() and d > 0 else None
        except Exception:
            return None

    low_dec = _dec_or_none(parsed.get("low_usd")) or (mid_val * Decimal("0.85")).quantize(Decimal("0.01"))
    high_dec = _dec_or_none(parsed.get("high_usd")) or (mid_val * Decimal("1.15")).quantize(Decimal("0.01"))
    if low_dec > mid_val:
        low_dec = mid_val
    if high_dec < mid_val:
        high_dec = mid_val
    low_str = str(low_dec)
    high_str = str(high_dec)
    drivers = [str(d).strip() for d in (parsed.get("valuation_drivers") or []) if str(d).strip()]
    if not photo_inspected:
        drivers.append("Surface condition was not visually inspected (text-only appraisal).")

    valid_tiers = {"BULLION", "SEMI_NUMISMATIC", "KEY_DATE_COLLECTIBLE", "NUMISMATIC"}
    tier = str(parsed.get("collectibility_tier") or "").upper()
    if tier not in valid_tiers:
        tier = "BULLION" if "bullion" in str(parsed).lower() else "SEMI_NUMISMATIC"

    upside_str: str | None = None
    if is_raw_gradeable and parsed.get("grading_upside_usd") not in (None, ""):
        try:
            upside_str = str(Decimal(str(parsed["grading_upside_usd"])).quantize(Decimal("0.01")))
        except Exception:
            upside_str = None

    raw_cond = str(parsed.get("raw_condition") or "").strip().upper()
    if raw_cond not in {"NM", "LP", "MP", "HP", "DMG"}:
        raw_cond = ""

    grounded_comps = extract_grounding_market_comps(grounded_sources or [], text_context=raw_text)
    normalized = {
        "low_usd": low_str or str((mid_val * Decimal("0.85")).quantize(Decimal("0.01"))),
        "mid_usd": str(mid_val),
        "high_usd": high_str or str((mid_val * Decimal("1.15")).quantize(Decimal("0.01"))),
        "valuation_drivers": drivers[:6],
        "collectibility_tier": tier,
        "hold_outlook": str(parsed.get("hold_outlook") or "").strip(),
        "inferred_specs": parsed.get("inferred_specs") if isinstance(parsed.get("inferred_specs"), dict) else {},
        "photo_inspected": photo_inspected,
        "grounded_sources": grounded_sources or [],
        "grounded_comps": grounded_comps,
        "grounding_status": grounding_status,
        "estimated_grade": str(parsed.get("estimated_grade") or "").strip()[:32] if is_raw_gradeable else "",
        "estimated_grade_range": str(parsed.get("estimated_grade_range") or "").strip()[:32] if is_raw_gradeable else "",
        "estimated_grade_rationale": str(parsed.get("estimated_grade_rationale") or "").strip() if is_raw_gradeable else "",
        "raw_condition": raw_cond if is_raw_gradeable else "",
        "grading_upside_usd": upside_str,
        "normalized_title": str(parsed.get("normalized_title") or "").strip()[:200],
    }
    return mid_val, normalized


def _extract_gemini_grounded_sources(data: dict[str, Any]) -> list[dict[str, str]]:
    from urllib.parse import urlparse

    chunks = (
        data.get("candidates", [{}])[0]
        .get("groundingMetadata", {})
        .get("groundingChunks", [])
    )
    out: list[dict[str, str]] = []
    for chunk in chunks:
        web = chunk.get("web") or {}
        uri = str(web.get("uri") or "").strip()
        title = str(web.get("title") or "").strip()
        if uri and urlparse(uri).scheme.lower() in {"http", "https"}:
            out.append({"title": title or uri, "uri": uri})
    return out[:5]


def estimate_item_value_with_ai(
    item: CollectionItem,
    workspace: Workspace,
    *,
    include_photos: bool = True,
) -> tuple[Decimal | None, dict[str, Any]]:
    """Multimodal AI appraisal using item photos (when present), optional search grounding, and raw grade estimation."""
    from apps.accounts.platform_settings import get_platform_setting
    from apps.accounts.platform_vision import (
        PlatformVisionQuotaExceeded,
        platform_gemini_api_key,
        platform_gemini_model,
        refund_platform_vision_unit,
        reserve_platform_vision_unit,
    )

    gemini_key = _get_secret(workspace, ProviderCredential.Provider.GEMINI)
    openai_key = _get_secret(workspace, ProviderCredential.Provider.OPENAI_API_KEY)
    anthropic_key = _get_secret(workspace, ProviderCredential.Provider.ANTHROPIC_API_KEY)
    groq_key = _get_secret(workspace, ProviderCredential.Provider.GROQ_API_KEY)
    openrouter_key = _get_secret(workspace, ProviderCredential.Provider.OPENROUTER_API_KEY)
    ollama_url = _get_secret(workspace, ProviderCredential.Provider.OLLAMA_URL)
    ollama_model = _get_secret(workspace, ProviderCredential.Provider.OLLAMA_MODEL) or "qwen3-vl:8b"
    has_byok = bool(
        gemini_key or openai_key or anthropic_key or groq_key or openrouter_key or ollama_url
    )
    platform_key = platform_gemini_api_key() if not has_byok else ""
    platform_ollama_url = (
        get_platform_setting("PLATFORM_OLLAMA_URL", "").strip() if not has_byok else ""
    )
    platform_ollama_text_url = (
        (get_platform_setting("PLATFORM_OLLAMA_TEXT_URL", "").strip() or platform_ollama_url)
        if not has_byok
        else ""
    )
    platform_ollama_model = (
        get_platform_setting("PLATFORM_OLLAMA_VISION_MODEL", "qwen3-vl:8b").strip()
        or "qwen3-vl:8b"
    )
    platform_ollama_text_model = (
        get_platform_setting("PLATFORM_OLLAMA_TEXT_MODEL", "qwen3:8b").strip()
        or "qwen3:8b"
    )
    if not has_byok and not platform_key and not platform_ollama_url and not platform_ollama_text_url:
        return None, {}

    encoded_photos = (
        _collect_item_photo_b64(item, limit=2, max_dimension=768) if include_photos else []
    )
    photo_inspected = len(encoded_photos) > 0
    is_raw_gradeable = (
        include_photos
        and item.grading_service == CollectionItem.GradingService.NONE
        and item.category in {"COIN", "PAPER", "FLIPPER", "ROUND", "CARD"}
    )
    if item.is_card_item:
        grade_scale = "TCG/Sports 1-10 scale (evaluating centering, corners, edges, and surface)"
        raw_grade_schema = (
            f', "estimated_grade": "<{grade_scale}, e.g. 8 or PSA 9 Est.>", '
            '"estimated_grade_range": "<e.g. 7-8.5>", '
            '"raw_condition": "NM|LP|MP|HP|DMG", '
            '"estimated_grade_rationale": "<centering, corners, edges, and surface notes>", '
            '"grading_upside_usd": <net USD gain/loss after ~$20-$25 card grading fees>'
            if is_raw_gradeable
            else ""
        )
        expert_role = "trading card and sports card appraiser"
    else:
        grade_scale = "PMG 1-70 paper currency scale" if item.category == "PAPER" else "Sheldon 1-70 coin scale"
        raw_grade_schema = (
            f', "estimated_grade": "<{grade_scale}, e.g. AU55 or MS63>", '
            '"estimated_grade_range": "<e.g. AU50-AU58>", '
            '"estimated_grade_rationale": "<surface, luster, wear, strike notes>", '
            '"grading_upside_usd": <net USD gain/loss after ~$40 grading fees>'
            if is_raw_gradeable
            else ""
        )
        expert_role = "numismatist and bullion appraiser"

    attrs = dict(getattr(item, "attributes", None) or {})
    slab_desig = str(attrs.get("slab_designation") or "")
    from apps.catalog.reference_data.value_drivers import detect_value_drivers

    val_drivers = detect_value_drivers(
        f"{item.title} {item.series} {item.notes}",
        variety=str(item.variety or ""),
        error_type=str(item.error_type or ""),
        slab_designation=slab_desig,
        grading_service=str(item.grading_service or ""),
    )
    driver_prompt_block = (
        f"\nDetected key value drivers / holder tier (MUST factor into valuation):\n{val_drivers['prompt_summary']}\n"
        if val_drivers.get("prompt_summary")
        else ""
    )

    prompt = (
        f"You are an expert {expert_role}. Analyze the item metadata"
        + (" and attached obverse/reverse/slab photos" if photo_inspected else " (no photos attached)")
        + " and return ONLY valid JSON with these exact keys:\n"
        '{"low_usd": <number>, "mid_usd": <number>, "high_usd": <number>, '
        '"normalized_title": "<clean uniform collector title, e.g. 1893-S Morgan Silver Dollar, no hype words>", '
        '"valuation_drivers": ["<reason 1>", "<reason 2>"], '
        '"collectibility_tier": "BULLION|SEMI_NUMISMATIC|KEY_DATE_COLLECTIBLE|NUMISMATIC", '
        '"hold_outlook": "<1-2 sentence hold vs liquidity thesis, including grading upside if raw>"'
        + raw_grade_schema
        + "}\n\n"
        "Fractional / micro precious-metal rules:\n"
        "- Read stamped weight legends from photos before pricing.\n"
        "- Do not invent catalog specifications (mintage, composition, diameter, thickness, edge, or designer).\n"
        + driver_prompt_block
        + "\n"
        f"Title: {item.title}\nCategory: {item.category}\nCountry: {item.country}\n"
        f"Year: {item.year}\nMint/Refiner: {item.mint_or_refiner}\nMint Mark: {item.mint_mark}\n"
        f"Denomination: {item.denomination}\nSeries: {item.series}\nVariety: {item.variety}\n"
        f"Error Type: {item.error_type}\nSlab Designation: {slab_desig}\n"
        f"Grading: {item.grading_service} {item.grade} (Est: {item.estimated_grade})\n"
        f"Metal: {item.metal_type} {item.fine_troy_oz} fine ozt | Melt floor: ${item.melt_value_unit}\n"
        f"Weight: {item.weight_value} {item.weight_unit} | Diameter mm: {item.diameter_mm}\n"
    )

    deadline = time.monotonic() + 40.0
    gemini_quota_hit = False
    grounding_enabled = bool(getattr(settings, "GEMINI_SEARCH_GROUNDING_ENABLED", True))

    def _run_gemini_modes(
        *,
        url: str,
        api_key: str,
        parts: list[dict[str, Any]],
        system_text: str,
        grounding_modes: tuple[bool, ...],
        model_label: str,
    ) -> tuple[Decimal | None, dict[str, Any], bool, Exception | None]:
        last_exc: Exception | None = None
        for use_grounding in grounding_modes:
            remaining = deadline - time.monotonic()
            if remaining < 4.0:
                break
            payload_body: dict[str, Any] = {"contents": [{"parts": parts}]}
            if system_text:
                payload_body["systemInstruction"] = {"parts": [{"text": system_text}]}
            payload_body["generationConfig"] = (
                {"temperature": 0.1, "maxOutputTokens": 768, "thinkingConfig": {"thinkingBudget": 0}}
                if use_grounding
                else {
                    "responseMimeType": "application/json",
                    "temperature": 0.1,
                    "maxOutputTokens": 768,
                    "thinkingConfig": {"thinkingBudget": 0},
                }
            )
            if use_grounding:
                payload_body["tools"] = [{"google_search": {}}]
            try:
                with httpx.Client(timeout=min(25.0, remaining)) as client:
                    resp = client.post(url, json=payload_body, headers={"x-goog-api-key": api_key})
                    resp.raise_for_status()
                    data = resp.json()
                text_out = _extract_gemini_text(data)
                parsed = _extract_json_block(text_out)
                grounded = _extract_gemini_grounded_sources(data) if use_grounding else []
                val, normalized = _normalize_ai_appraisal(
                    parsed,
                    photo_inspected,
                    is_raw_gradeable=is_raw_gradeable,
                    grounded_sources=grounded,
                    raw_text=text_out,
                )
                if val is not None:
                    normalized["grounding_status"] = _resolve_grounding_status(
                        grounding_enabled=grounding_enabled,
                        use_grounding=use_grounding,
                        grounded_sources=grounded,
                        grounded_comps=normalized.get("grounded_comps"),
                    )
                    return val, normalized, False, None
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "Gemini AI appraisal (model=%s, grounding=%s) failed: %s",
                    model_label,
                    use_grounding,
                    _sanitize_error_message(str(exc)),
                )
                if _is_retryable_quota_error(exc):
                    return None, {}, True, exc
        return None, {}, False, last_exc

    if platform_key:
        from apps.vision.prompt_prefix import split_instruction_prefix

        system_text, user_text = split_instruction_prefix(prompt)
        parts: list[dict[str, Any]] = [{"text": user_text}]
        for mime, b64 in encoded_photos:
            parts.append({"inlineData": {"mimeType": mime, "data": b64}})
        primary_model = platform_gemini_model()
        platform_models = (primary_model,) + tuple(
            m for m in GEMINI_VISION_MODELS if m != primary_model
        )
        owner = workspace.owner
        reserved = False
        try:
            reserved = reserve_platform_vision_unit(owner)
        except PlatformVisionQuotaExceeded:
            raise
        try:
            if deadline - time.monotonic() < 4.0:
                raise RuntimeError("Platform Gemini appraisal budget exhausted")
            last_exc: Exception | None = None
            for idx, model_name in enumerate(platform_models):
                if deadline - time.monotonic() < 4.0:
                    break
                url = (
                    "https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{model_name}:generateContent"
                )
                grounding_modes = (True, False) if (grounding_enabled and idx == 0) else (False,)
                val, normalized, _quota_hit, model_exc = _run_gemini_modes(
                    url=url,
                    api_key=platform_key,
                    parts=parts,
                    system_text=system_text,
                    grounding_modes=grounding_modes,
                    model_label=model_name,
                )
                if val is not None:
                    normalized["ai_provider"] = "PLATFORM_GEMINI"
                    logger.info(
                        "platform_gemini appraisal user_id=%s workspace_id=%s grounding=%s",
                        owner.id,
                        workspace.id,
                        normalized.get("grounding_status"),
                    )
                    return val, normalized
                if model_exc is not None:
                    last_exc = model_exc
            if last_exc is not None:
                raise last_exc
            raise RuntimeError("Platform Gemini appraisal returned no usable value")
        except PlatformVisionQuotaExceeded:
            raise
        except Exception as exc:
            if reserved:
                refund_platform_vision_unit(owner)
            logger.warning(
                "Platform Gemini AI appraisal failed: %s",
                _sanitize_error_message(str(exc)),
            )
            if not platform_ollama_url:
                return None, {}

    selected_ollama_url = platform_ollama_url if encoded_photos else platform_ollama_text_url
    if selected_ollama_url and not _is_platform_ollama_in_cooldown() and deadline - time.monotonic() >= 5.0:
        try:
            msg: dict[str, Any] = {"role": "user", "content": prompt}
            if encoded_photos:
                msg["images"] = [b64 for _, b64 in encoded_photos]
            max_ollama_timeout = _get_platform_float("PLATFORM_OLLAMA_TIMEOUT_SECONDS", 25.0)
            selected_ollama_model = (
                platform_ollama_model if encoded_photos else platform_ollama_text_model
            )
            parsed, _ = _post_ollama_chat(
                selected_ollama_url,
                selected_ollama_model,
                [msg],
                timeout=min(max_ollama_timeout, deadline - time.monotonic()),
            )
            val, normalized = _normalize_ai_appraisal(
                parsed, photo_inspected, is_raw_gradeable=is_raw_gradeable
            )
            if val is not None:
                normalized["ai_provider"] = "PLATFORM_OLLAMA"
                return val, normalized
        except Exception as exc:
            _mark_platform_ollama_cooldown()
            logger.warning(
                "Platform Ollama AI appraisal failed: %s",
                _sanitize_error_message(str(exc)),
            )
        if not has_byok:
            return None, {}

    if gemini_key:
        if _is_gemini_in_cooldown(workspace):
            gemini_quota_hit = True
        else:
            from apps.vision.prompt_prefix import split_instruction_prefix

            system_text, user_text = split_instruction_prefix(prompt)
            parts: list[dict[str, Any]] = [{"text": user_text}]
            for mime, b64 in encoded_photos:
                parts.append({"inlineData": {"mimeType": mime, "data": b64}})

            for model_name in GEMINI_VISION_MODELS:
                if deadline - time.monotonic() < 4.0:
                    break
                url = (
                    "https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{model_name}:generateContent"
                )
                # Ground only on primary flash model when search grounding is enabled
                grounding_modes = (
                    (True, False)
                    if (grounding_enabled and model_name == GEMINI_VISION_MODELS[0])
                    else (False,)
                )
                val, normalized, quota_exhausted, _last_exc = _run_gemini_modes(
                    url=url,
                    api_key=gemini_key,
                    parts=parts,
                    system_text=system_text,
                    grounding_modes=grounding_modes,
                    model_label=model_name,
                )
                if val is not None:
                    normalized["ai_provider"] = "GEMINI"
                    normalized["gemini_quota_hit"] = False
                    return val, normalized
                if quota_exhausted:
                    gemini_quota_hit = True
                    continue
            if gemini_quota_hit:
                _mark_gemini_cooldown(workspace)

    raw_images_for_compat: list[tuple[bytes, str]] | None = (
        [(base64.b64decode(b64), mime) for mime, b64 in encoded_photos] if encoded_photos else None
    )

    if openai_key and not _is_provider_in_cooldown("openai", workspace) and deadline - time.monotonic() >= 4.0:
        openai_appraisal_models = (
            (OPENAI_VISION_MODEL,) + tuple(m for m in OPENAI_VISION_MODELS if m != OPENAI_VISION_MODEL)
            if raw_images_for_compat
            else (OPENAI_TEXT_MODEL,)
        )
        for o_model in openai_appraisal_models:
            try:
                res = _call_openai_compat_chat(
                    OPENAI_CHAT_URL,
                    openai_key,
                    o_model,
                    prompt,
                    images=raw_images_for_compat,
                    timeout=min(25.0, deadline - time.monotonic()),
                )
                val, normalized = _normalize_ai_appraisal(
                    res["parsed"], photo_inspected, is_raw_gradeable=is_raw_gradeable
                )
                if val is not None:
                    normalized["ai_provider"] = "OPENAI"
                    return val, normalized
                break
            except Exception as exc:
                err_msg = _sanitize_error_message(str(exc))
                logger.warning("OpenAI AI appraisal (%s) failed: %s", o_model, err_msg)
                if _is_quota_error(err_msg):
                    _mark_provider_cooldown("openai", workspace)
                    break

    if anthropic_key and not _is_provider_in_cooldown("claude", workspace) and deadline - time.monotonic() >= 4.0:
        claude_appraisal_models = (
            (ANTHROPIC_VISION_MODEL,) + tuple(m for m in ANTHROPIC_VISION_MODELS if m != ANTHROPIC_VISION_MODEL)
            if raw_images_for_compat
            else (ANTHROPIC_TEXT_MODEL,)
        )
        for c_model in claude_appraisal_models:
            try:
                res = _call_anthropic_messages(
                    anthropic_key,
                    c_model,
                    prompt,
                    images=raw_images_for_compat,
                    timeout=min(25.0, deadline - time.monotonic()),
                )
                val, normalized = _normalize_ai_appraisal(
                    res["parsed"], photo_inspected, is_raw_gradeable=is_raw_gradeable
                )
                if val is not None:
                    normalized["ai_provider"] = "CLAUDE"
                    return val, normalized
                break
            except Exception as exc:
                err_msg = _sanitize_error_message(str(exc))
                logger.warning("Claude AI appraisal (%s) failed: %s", c_model, err_msg)
                if _is_quota_error(err_msg):
                    _mark_provider_cooldown("claude", workspace)
                    break

    if groq_key and deadline - time.monotonic() >= 4.0:
        groq_appraisal_models = (
            (GROQ_VISION_MODEL,) + tuple(m for m in GROQ_VISION_MODELS if m != GROQ_VISION_MODEL)
            if raw_images_for_compat
            else (GROQ_TEXT_MODEL,)
        )
        for g_model in groq_appraisal_models:
            try:
                res = _call_openai_compat_chat(
                    GROQ_CHAT_URL,
                    groq_key,
                    g_model,
                    prompt,
                    images=raw_images_for_compat,
                    timeout=min(25.0, deadline - time.monotonic()),
                )
                val, normalized = _normalize_ai_appraisal(
                    res["parsed"], photo_inspected, is_raw_gradeable=is_raw_gradeable
                )
                if val is not None:
                    return val, normalized
                break
            except Exception as exc:
                logger.warning(
                    "Groq AI appraisal (%s) failed: %s", g_model, _sanitize_error_message(str(exc))
                )

    if openrouter_key and deadline - time.monotonic() >= 4.0:
        openrouter_appraisal_models = (
            (OPENROUTER_VISION_MODEL,) + tuple(m for m in OPENROUTER_VISION_MODELS if m != OPENROUTER_VISION_MODEL)
            if raw_images_for_compat
            else (OPENROUTER_TEXT_MODEL,)
        )
        for o_model in openrouter_appraisal_models:
            try:
                res = _call_openai_compat_chat(
                    OPENROUTER_CHAT_URL,
                    openrouter_key,
                    o_model,
                    prompt,
                    images=raw_images_for_compat,
                    extra_headers={"HTTP-Referer": "https://stackerstash.com", "X-Title": "Stacker Stash"},
                    timeout=min(25.0, deadline - time.monotonic()),
                )
                val, normalized = _normalize_ai_appraisal(
                    res["parsed"], photo_inspected, is_raw_gradeable=is_raw_gradeable
                )
                if val is not None:
                    return val, normalized
                break
            except Exception as exc:
                logger.warning(
                    "OpenRouter AI appraisal (%s) failed: %s",
                    o_model,
                    _sanitize_error_message(str(exc)),
                )

    if ollama_url and deadline - time.monotonic() >= 4.0:
        try:
            msg: dict[str, Any] = {"role": "user", "content": prompt}
            if encoded_photos:
                msg["images"] = [b64 for _, b64 in encoded_photos]
            parsed, _ = _post_ollama_chat(
                ollama_url,
                ollama_model,
                [msg],
                timeout=min(25.0, deadline - time.monotonic()),
            )
            val, normalized = _normalize_ai_appraisal(
                parsed, photo_inspected, is_raw_gradeable=is_raw_gradeable
            )
            if val is not None:
                normalized["ai_provider"] = "OLLAMA"
                normalized["gemini_quota_hit"] = gemini_quota_hit
                return val, normalized
        except Exception as exc:
            logger.warning("Ollama AI appraisal failed: %s", _sanitize_error_message(str(exc)))

    return None, {"gemini_quota_hit": gemini_quota_hit} if gemini_quota_hit else {}


_PHOTO_SPEC_VALID_CATEGORIES = frozenset({"COIN", "PAPER", "BAR", "ROUND", "CARD", "SLAB", "FLIPPER", "OTHER"})
_PHOTO_SPEC_VALID_METALS = frozenset({
    "NONE",
    "GOLD",
    "SILVER",
    "PLATINUM",
    "PALLADIUM",
    "COPPER",
    "CLAD",
    "NICKEL",
    "BRONZE",
    "BRASS",
    "TITANIUM",
    "STEEL",
    "ZINC",
    "ALUMINUM",
})
_PHOTO_SPEC_VALID_UNITS = frozenset({"OZ_T", "OZ_AVDP", "G", "KG"})
_PHOTO_SPEC_VALID_TIERS = frozenset({"BULLION", "SEMI_NUMISMATIC", "KEY_DATE_COLLECTIBLE", "NUMISMATIC"})


def _parse_opt_decimal(val: Any, places: str, *, allow_zero: bool = False) -> Decimal | None:
    if val in (None, ""):
        return None
    try:
        dec = Decimal(str(val)).quantize(Decimal(places), rounding=ROUND_HALF_UP)
        if not dec.is_finite():
            return None
        if allow_zero:
            return dec if dec >= Decimal("0") else None
        return dec if dec > Decimal("0") else None
    except Exception:
        return None


def _normalize_photo_spec_inspection(
    parsed: dict[str, Any],
    *,
    provider: str,
) -> dict[str, Any] | None:
    if not isinstance(parsed, dict) or not parsed:
        return None

    cat = str(parsed.get("category") or "").strip().upper()
    cat = cat if cat in _PHOTO_SPEC_VALID_CATEGORIES else ""
    metal = str(parsed.get("metal_type") or "").strip().upper()
    metal = metal if metal in _PHOTO_SPEC_VALID_METALS else ""
    unit = str(parsed.get("weight_unit") or "").strip().upper()
    unit = unit if unit in _PHOTO_SPEC_VALID_UNITS else ""
    conf = str(parsed.get("weight_confidence") or "MEDIUM").strip().upper()
    if conf not in {"HIGH", "MEDIUM", "LOW"}:
        conf = "MEDIUM"
    tier = str(parsed.get("collectibility_tier") or "").strip().upper()
    if tier not in _PHOTO_SPEC_VALID_TIERS:
        tier = ""

    wt_val = _parse_opt_decimal(parsed.get("weight_value"), "0.000001", allow_zero=True)
    purity = _parse_opt_decimal(parsed.get("purity"), "0.000001")
    if purity is not None and purity > Decimal("1.000000"):
        purity = (purity / Decimal("1000")).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
        if purity > Decimal("1.000000"):
            purity = None
    gross_g = _parse_opt_decimal(parsed.get("gross_weight_grams"), "0.0001")
    diameter_mm = _parse_opt_decimal(parsed.get("diameter_mm"), "0.01")
    thickness_mm = _parse_opt_decimal(parsed.get("thickness_mm"), "0.01")

    mintage_val: int | None = None
    raw_mintage = parsed.get("mintage")
    if raw_mintage not in (None, ""):
        try:
            m_int = int(str(raw_mintage).replace(",", "").strip())
            if m_int > 0:
                mintage_val = m_int
        except Exception:
            mintage_val = None

    drivers = [
        str(d).strip()
        for d in (parsed.get("valuation_drivers") or [])
        if str(d).strip()
    ][:6]

    return {
        "ai_provider": provider,
        "corrected_title": str(parsed.get("corrected_title") or "").strip()[:200],
        "category": cat,
        "metal_type": metal,
        "weight_value": wt_val,
        "weight_unit": unit,
        "purity": purity,
        "gross_weight_grams": gross_g,
        "weight_confidence": conf,
        "weight_evidence": str(parsed.get("weight_evidence") or "").strip()[:240],
        "country": str(parsed.get("country") or "").strip()[:100],
        "year": str(parsed.get("year") or "").strip()[:24],
        "mint_mark": str(parsed.get("mint_mark") or "").strip()[:16],
        "mint_or_refiner": str(parsed.get("mint_or_refiner") or "").strip()[:120],
        "denomination": str(parsed.get("denomination") or "").strip()[:60],
        "series": str(parsed.get("series") or "").strip()[:120],
        "variety": str(parsed.get("variety") or "").strip()[:120],
        "cert_number": str(parsed.get("cert_number") or "").strip()[:64],
        "composition": str(parsed.get("composition") or "").strip()[:160],
        "mintage": mintage_val,
        "diameter_mm": diameter_mm,
        "thickness_mm": thickness_mm,
        "edge_type": str(parsed.get("edge_type") or "").strip()[:60],
        "designer": str(parsed.get("designer") or "").strip()[:120],
        "estimated_grade": str(parsed.get("estimated_grade") or "").strip()[:32],
        "estimated_grade_range": str(parsed.get("estimated_grade_range") or "").strip()[:32],
        "estimated_grade_rationale": str(parsed.get("estimated_grade_rationale") or "").strip()[:600],
        "collectibility_tier": tier,
        "hold_outlook": str(parsed.get("hold_outlook") or "").strip()[:600],
        "valuation_drivers": drivers,
    }


def inspect_item_weight_and_specs_from_photos(
    item: CollectionItem,
    workspace: Workspace,
) -> dict[str, Any] | None:
    """Inspect item photos with multimodal AI to verify stamped weight, metal, purity, and missing specs."""
    encoded_photos = _collect_item_photo_b64(item, limit=2, max_dimension=1024)
    if not encoded_photos:
        return None

    from apps.accounts.platform_vision import platform_gemini_api_key, platform_gemini_model

    gemini_key = _get_secret(workspace, ProviderCredential.Provider.GEMINI)
    openrouter_key = _get_secret(workspace, ProviderCredential.Provider.OPENROUTER_API_KEY)
    groq_key = _get_secret(workspace, ProviderCredential.Provider.GROQ_API_KEY)
    has_byok = bool(gemini_key or openrouter_key or groq_key)
    platform_key = platform_gemini_api_key() if not has_byok else ""
    if not has_byok and not platform_key:
        return None

    prompt = (
        "Inspect the provided image(s) of this collectible/bullion item and return ONLY valid JSON with these exact keys:\n"
        "{\n"
        '  "corrected_title": "",\n'
        '  "category": "COIN|PAPER|BAR|ROUND|CARD|SLAB|OTHER",\n'
        '  "metal_type": "NONE|GOLD|SILVER|PLATINUM|PALLADIUM|COPPER|CLAD|NICKEL|BRONZE|BRASS|TITANIUM|STEEL|ZINC|ALUMINUM",\n'
        '  "weight_value": 0.0,\n'
        '  "weight_unit": "OZ_T|OZ_AVDP|G|KG",\n'
        '  "purity": 0.0,\n'
        '  "gross_weight_grams": 0.0,\n'
        '  "weight_confidence": "HIGH|MEDIUM|LOW",\n'
        '  "weight_evidence": "exact inscription or standard mint spec observed on photo",\n'
        '  "country": "",\n'
        '  "year": "",\n'
        '  "mint_mark": "",\n'
        '  "mint_or_refiner": "",\n'
        '  "denomination": "",\n'
        '  "series": "",\n'
        '  "variety": "",\n'
        '  "cert_number": "",\n'
        '  "composition": "",\n'
        '  "mintage": null,\n'
        '  "diameter_mm": null,\n'
        '  "thickness_mm": null,\n'
        '  "edge_type": "",\n'
        '  "designer": "",\n'
        '  "estimated_grade": "",\n'
        '  "estimated_grade_range": "",\n'
        '  "estimated_grade_rationale": "",\n'
        '  "collectibility_tier": "BULLION|SEMI_NUMISMATIC|KEY_DATE_COLLECTIBLE|NUMISMATIC",\n'
        '  "hold_outlook": "",\n'
        '  "valuation_drivers": []\n'
        "}\n\n"
        "Strict inspection rules:\n"
        "- Populate corrected_title ONLY when the existing title clearly misidentifies the item visible in the photo "
        "(e.g. a 25C Washington Quarter mislabeled as an American Silver Eagle, or wrong denomination/series/year contradicted by the slab/coin); "
        'otherwise leave corrected_title as "".\n'
        "- For alloyed coins (purity < 0.98, e.g. 90% silver US coins, 40% silver halves, 10% silver Mexico Pesos), ALWAYS report weight_value "
        'as the coin\'s gross weight in grams with weight_unit "G" (e.g. 26.73 G for Morgan/Peace Dollar, 6.25 G for 1992-2018 Silver Proof Quarter, 16.0 G for 1957-67 Mexico Peso).\n'
        "- Read stamped inscriptions (1 OZ, 1/10 OZ, 1/500 OZ, 1/1000 OZ, 0.5g, 1g, 5g, 10g, 100g, 1 AVDP OZ, "
        ".999 FINE SILVER, .9999 GOLD, .999 COPPER, etc.) directly from the images.\n"
        "- Distinguish fineness stamps (999, 999.9, 999.5, .925, .900) from weights; NEVER report a fineness number as weight_value in grams.\n"
        "- For standard circulating/numismatic coins, return authoritative mint specs (e.g. Morgan/Peace Dollar 26.73g 0.900 SILVER; "
        "US clad Quarter 5.67g NONE; US S-mint Silver Proof Quarter 6.25g 0.900 SILVER or 2019+ 6.343g 0.999 SILVER; "
        "Roosevelt clad Dime 2.268g NONE; Jefferson Nickel 5.00g NONE; Lincoln Zinc Cent 2.50g / Copper Cent 3.11g / 1943 Steel Cent 2.70g NONE; "
        "1957-1967 Mexico 1 Peso 16.0g 0.100 SILVER; St. Helena 10p clad NONE 3.25g; paper banknotes gross_weight_grams 1.0, metal_type NONE, weight_value 0).\n"
        "- For gold-plated or ruthenium-plated novelty coins, return metal_type NONE, weight_value 0, and base coin gross_weight_grams.\n"
        "- For copper bullion rounds/bars stamped 1 oz / AVDP oz, use metal_type COPPER, weight_value 1.0, weight_unit OZ_AVDP, gross_weight_grams 28.3495.\n"
        "- Only classify as CARD for actual trading/sports cards (Pokemon, MTG, Topps, Panini); bullion/coins in capsules or assay cards are BAR, ROUND, COIN, or PAPER.\n\n"
        f"Existing metadata:\n"
        f"Title: {item.title}\nCategory: {item.category}\nYear: {item.year}\nSeries: {item.series}\n"
        f"Country: {item.country}\nDenomination: {item.denomination}\n"
        f"Grading: {item.grading_service} {item.grade}\n"
        f"Current metal/weight: {item.metal_type} {item.weight_value} {item.weight_unit} purity={item.purity} gross_g={item.gross_weight_grams}\n"
    )

    def _call_gemini(api_key: str, models: tuple[str, ...], provider_label: str) -> dict[str, Any] | None:
        parts: list[dict[str, Any]] = [{"text": prompt}]
        for mime, b64 in encoded_photos:
            parts.append({"inlineData": {"mimeType": mime, "data": b64}})
        payload_body = {
            "contents": [{"parts": parts}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.1,
                "maxOutputTokens": 1024,
                "thinkingConfig": {"thinkingBudget": 0},
            },
        }
        for model_name in models:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
            for attempt in range(3):
                try:
                    with httpx.Client(timeout=30.0) as client:
                        resp = client.post(url, json=payload_body, headers={"x-goog-api-key": api_key})
                        resp.raise_for_status()
                        data = resp.json()
                    parsed = _extract_json_block(_extract_gemini_text(data))
                    res = _normalize_photo_spec_inspection(parsed, provider=provider_label)
                    if res is not None:
                        return res
                    break
                except Exception as exc:
                    logger.warning(
                        "Photo weight inspection (%s/%s attempt=%s) failed: %s",
                        provider_label,
                        model_name,
                        attempt + 1,
                        _sanitize_error_message(str(exc)),
                    )
                    if _is_retryable_quota_error(exc) and attempt < 2:
                        time.sleep(4.0 if attempt == 0 else 10.0)
                        continue
                    break
        return None

    if gemini_key:
        res = _call_gemini(gemini_key, GEMINI_VISION_MODELS, "GEMINI")
        if res is not None:
            return res

    raw_images_for_compat = [(base64.b64decode(b64), mime) for mime, b64 in encoded_photos]
    if openrouter_key:
        for o_model in (OPENROUTER_VISION_MODEL,) + tuple(m for m in OPENROUTER_VISION_MODELS if m != OPENROUTER_VISION_MODEL):
            try:
                out = _call_openai_compat_chat(
                    OPENROUTER_CHAT_URL,
                    openrouter_key,
                    o_model,
                    prompt,
                    images=raw_images_for_compat,
                    extra_headers={"HTTP-Referer": "https://stackerstash.com", "X-Title": "Stacker Stash"},
                    timeout=30.0,
                )
                res = _normalize_photo_spec_inspection(out.get("parsed") or {}, provider="OPENROUTER")
                if res is not None:
                    return res
            except Exception as exc:
                logger.warning("Photo weight inspection (OpenRouter/%s) failed: %s", o_model, _sanitize_error_message(str(exc)))

    if groq_key:
        for g_model in (GROQ_VISION_MODEL,) + tuple(m for m in GROQ_VISION_MODELS if m != GROQ_VISION_MODEL):
            try:
                out = _call_openai_compat_chat(
                    GROQ_CHAT_URL,
                    groq_key,
                    g_model,
                    prompt,
                    images=raw_images_for_compat,
                    timeout=30.0,
                )
                res = _normalize_photo_spec_inspection(out.get("parsed") or {}, provider="GROQ")
                if res is not None:
                    return res
            except Exception as exc:
                logger.warning("Photo weight inspection (Groq/%s) failed: %s", g_model, _sanitize_error_message(str(exc)))

    if platform_key:
        return _call_gemini(platform_key, (platform_gemini_model(),), "PLATFORM_GEMINI")

    return None

