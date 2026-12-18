from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any

import httpx
from celery import shared_task
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import (
    ProviderCredential,
    Workspace,
    resolve_workspace_secret,
    validate_ollama_url,
)
from apps.catalog.models import CollectionItem
from apps.catalog.reference_catalog import match_static_reference
from apps.catalog.taxonomy import (
    MAIN_BARS,
    MAIN_CARDS,
    MAIN_COINS,
    MAIN_OTHER,
    MAIN_PAPER,
    MAIN_ROUNDS,
    SORT_TO_MAIN,
    apply_assignment,
    assignment_from_node,
    ensure_path,
)

logger = logging.getLogger(__name__)

ANCIENT_KEYWORDS = (
    "ancient",
    "roman",
    "rome",
    "greek",
    "greece",
    "byzantine",
    "celtic",
    "denarius",
    "antoninianus",
    "aureus",
    "solidus",
    "sestertius",
    "tetradrachm",
    "drachm",
    "obol",
    "stater",
    "sasanian",
    "parthian",
    "ptolemaic",
    "seleucid",
    "judaean",
    "prutah",
    "shekel",
    "carthaginian",
)

ANCIENT_YEAR_RE = re.compile(r"\b\d+\s*(?:bc|bce)\b", re.IGNORECASE)

PAPER_KEYWORDS = (
    "banknote",
    "bank note",
    "paper currency",
    "paper money",
    "silver certificate",
    "gold certificate",
    "federal reserve note",
    "united states note",
    "treasury note",
    "fractional currency",
    "dollar bill",
    "confederate",
    "notgeld",
    "assignat",
    "goldback",
    "aurum",
    "note",
)

BAR_KEYWORDS = ("bar", "ingot", "loaf", "kit kat", "combibar")
ROUND_KEYWORDS = ("round", "medallion", "medal")
COIN_KEYWORDS = (
    "coin",
    "dollar",
    "cent",
    "dime",
    "quarter",
    "nickel",
    "penny",
    "peso",
    "sovereign",
    "eagle",
    "maple",
    "libertad",
    "krugerrand",
    "britannia",
    "philharmonic",
    "panda",
    "kookaburra",
    "denarius",
    "tetradrachm",
    "franc",
    "mark",
    "shilling",
    "crown",
    "florin",
    "rupee",
    "yen",
    "yuan",
)

COUNTRY_ALIASES: dict[str, str] = {
    "us": "United States",
    "u.s.": "United States",
    "u.s.a.": "United States",
    "usa": "United States",
    "united states": "United States",
    "united states of america": "United States",
    "america": "United States",
    "mx": "Mexico",
    "mex": "Mexico",
    "mexico": "Mexico",
    "estados unidos mexicanos": "Mexico",
    "ca": "Canada",
    "can": "Canada",
    "canada": "Canada",
    "uk": "United Kingdom",
    "u.k.": "United Kingdom",
    "gb": "United Kingdom",
    "great britain": "United Kingdom",
    "united kingdom": "United Kingdom",
    "england": "United Kingdom",
    "britain": "United Kingdom",
    "de": "Germany",
    "germany": "Germany",
    "deutsches reich": "Germany",
    "fr": "France",
    "france": "France",
    "ch": "Switzerland",
    "switzerland": "Switzerland",
    "cn": "China",
    "china": "China",
    "prc": "China",
    "au": "Australia",
    "australia": "Australia",
    "at": "Austria",
    "austria": "Austria",
    "za": "South Africa",
    "south africa": "South Africa",
    "jp": "Japan",
    "japan": "Japan",
    "ru": "Russia",
    "russia": "Russia",
    "ussr": "Russia",
    "soviet union": "Russia",
    "es": "Spain",
    "spain": "Spain",
    "it": "Italy",
    "italy": "Italy",
    "in": "India",
    "india": "India",
    "ie": "Ireland",
    "ireland": "Ireland",
    "nz": "New Zealand",
    "new zealand": "New Zealand",
    "ancient": "Ancient",
    "roman": "Ancient",
    "roman empire": "Ancient",
    "roman republic": "Ancient",
    "ancient greece": "Ancient",
    "ancient rome": "Ancient",
    "byzantine": "Ancient",
    "byzantine empire": "Ancient",
}

SERIES_COUNTRY_HINTS: tuple[tuple[tuple[str, ...], str], ...] = (
    (
        (
            "american silver eagle",
            "american gold eagle",
            "silver eagle",
            "gold eagle",
            "morgan dollar",
            "peace dollar",
            "walking liberty",
            "franklin half",
            "kennedy half",
            "mercury dime",
            "roosevelt dime",
            "barber",
            "standing liberty",
            "washington quarter",
            "buffalo nickel",
            "jefferson nickel",
            "indian head",
            "lincoln cent",
            "wheat cent",
            "federal reserve note",
            "silver certificate",
            "gold certificate",
            "united states note",
            "us mint",
            "goldback",
            "utah goldback",
            "nevada goldback",
            "new hampshire goldback",
            "wyoming goldback",
            "south dakota goldback",
            "florida goldback",
            "oklahoma goldback",
            "arizona goldback",
            "idaho goldback",
            "california goldback",
        ),
        "United States",
    ),
    (("libertad", "onza", "centenario", "casa de moneda", "banco de mexico", "mexican"), "Mexico"),
    (("maple leaf", "royal canadian mint"), "Canada"),
    (("britannia", "sovereign", "royal mint", "queen's beasts", "tudor beasts"), "United Kingdom"),
    (("krugerrand", "south african mint"), "South Africa"),
    (("kookaburra", "koala", "kangaroo", "lunar", "perth mint"), "Australia"),
    (("philharmonic", "wiener philharmoniker"), "Austria"),
    (("panda",), "China"),
)

REFINER_ALIASES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("geiger", "schloss guldengossa"), "Geiger Edelmetalle"),
    (("engelhard",), "Engelhard"),
    (("johnson matthey", "j.m.", "jm bullion bar"), "Johnson Matthey"),
    (("pamp", "pamp suisse", "fortuna"), "PAMP Suisse"),
    (("valcambi",), "Valcambi"),
    (("scottsdale",), "Scottsdale Mint"),
    (("sunshine mint", "sunshine minting", "smi"), "Sunshine Minting"),
    (("royal canadian mint", "rcm"), "Royal Canadian Mint"),
    (("perth mint",), "Perth Mint"),
    (("silvertowne", "silver towne"), "SilverTowne"),
    (("asahi",), "Asahi Refining"),
    (("monarch precious", "monarch"), "Monarch Precious Metals"),
    (("germania mint", "germania"), "Germania Mint"),
    (("pioneer metals", "pioneer"), "Pioneer Metals"),
    (("nadir",), "Nadir Metal Rafineri"),
    (("argor", "heraeus"), "Argor-Heraeus"),
    (("a-mark", "amark"), "A-Mark"),
    (("generic", "secondary market"), "Generic / Secondary Market"),
)

POURED_KEYWORDS = ("hand poured", "hand-poured", "poured", "cast bar", "artisan pour")

CARD_FRANCHISE_ALIASES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("pokémon", "pokemon", "pikachu", "charizard", "scarlet & violet", "sword & shield"), "Pokémon"),
    (("magic: the gathering", "magic the gathering", "mtg", "planeswalker"), "Magic: The Gathering"),
    (("yu-gi-oh", "yugioh", "blue-eyes", "dark magician"), "Yu-Gi-Oh!"),
    (("lorcana", "disney lorcana"), "Disney Lorcana"),
    (("one piece", "one-piece"), "One Piece"),
    (("baseball", "mlb", "bowman", "topps heritage", "topps series"), "Sports — Baseball"),
    (("basketball", "nba", "nba hoops"), "Sports — Basketball"),
    (("football", "nfl", "donruss", "gridiron"), "Sports — Football"),
)

CARD_KEYWORDS = (
    "trading card",
    "pokémon",
    "pokemon",
    "magic: the gathering",
    "magic the gathering",
    "yu-gi-oh",
    "yugioh",
    "lorcana",
    "rookie card",
    "holo rare",
    "topps",
    "panini",
)


@dataclass(frozen=True)
class SortResult:
    sort_category: str
    sort_subcategory: str
    taxonomy_segments: tuple[str, ...] = ()


def _is_goldback(item: CollectionItem, text: str) -> bool:
    return "goldback" in text or "aurum" in text


def _is_silverback(item: CollectionItem, text: str) -> bool:
    return "silverback" in text


def _is_frack(item: CollectionItem, text: str) -> bool:
    return "frack" in text or "frack pack" in text


def _is_flip_2x2(item: CollectionItem, text: str) -> bool:
    if item.category == CollectionItem.Category.FLIPPER:
        return True
    return "2x2" in text or ("flip" in text and "2x2" in text)


def _trading_franchise_segment(franchise: str) -> str:
    mapping = {
        "Pokémon": "Pokemon",
        "Pokemon": "Pokemon",
        "Magic: The Gathering": "Magic: The Gathering",
        "Sports — Baseball": "Baseball",
        "Sports — Basketball": "Basketball",
        "Sports — Football": "Football",
        "Other Cards": "Other",
    }
    return mapping.get(franchise, franchise or "Other")


def taxonomy_segments_for_sort(item: CollectionItem, sort_cat: str, subcat: str) -> tuple[str, ...]:
    """Build grounded taxonomy path segments from classification + item fields."""
    main = SORT_TO_MAIN.get(sort_cat, MAIN_OTHER)
    text = " ".join(
        filter(
            None,
            [
                item.title,
                item.series,
                item.denomination,
                item.notes,
                item.mint_or_refiner,
                subcat,
            ]
        )
    ).lower()
    attrs = item.attributes if isinstance(item.attributes, dict) else {}

    if sort_cat == CollectionItem.SortCategory.PAPER:
        if _is_goldback(item, text):
            return (MAIN_PAPER, "Goldback")
        if _is_silverback(item, text):
            return (MAIN_PAPER, "Silverback")
        country = subcat if subcat and subcat != "Uncategorized" else _normalize_country_or_era(item)
        if country and country != "Uncategorized":
            return (MAIN_PAPER, "World", country)
        return (MAIN_PAPER,)

    if sort_cat == CollectionItem.SortCategory.COIN:
        if _is_flip_2x2(item, text):
            return (MAIN_COINS, "Flip-2x2")
        country = subcat if subcat and subcat != "Uncategorized" else _normalize_country_or_era(item)
        if country == "United States":
            return (MAIN_COINS, "United States")
        if country and country != "Uncategorized":
            return (MAIN_COINS, "World", country)
        return (MAIN_COINS,)

    if sort_cat == CollectionItem.SortCategory.CARD:
        if _is_frack(item, text):
            return (MAIN_CARDS, "Frack")
        franchise = subcat or _normalize_card_franchise(item)
        seg = _trading_franchise_segment(franchise)
        segments = [MAIN_CARDS, "Trading", seg]
        team = str(attrs.get("team") or attrs.get("card_team") or "").strip()
        year = (item.year or str(attrs.get("card_year") or "")).strip()
        if team:
            segments.append(team)
        if year:
            segments.append(year)
        return tuple(segments)

    if sort_cat == CollectionItem.SortCategory.BAR:
        mint = subcat if subcat and subcat != "Uncategorized" else _normalize_mint_or_pourer(item)
        if mint and mint != "Uncategorized":
            return (MAIN_BARS, mint)
        return (MAIN_BARS,)

    if sort_cat == CollectionItem.SortCategory.ROUND:
        mint = subcat if subcat and subcat != "Uncategorized" else _normalize_mint_or_pourer(item)
        if mint and mint != "Uncategorized":
            return (MAIN_ROUNDS, mint)
        return (MAIN_ROUNDS,)

    return (main,)


def taxonomy_segments_from_candidate(candidate: dict[str, Any]) -> tuple[str, ...]:
    """Map a vision identify candidate dict onto taxonomy path segments (no DB write)."""
    stub = CollectionItem(
        category=str(candidate.get("category") or CollectionItem.Category.OTHER),
        title=str(candidate.get("title") or ""),
        country=str(candidate.get("country") or ""),
        year=str(candidate.get("year") or ""),
        mint_or_refiner=str(candidate.get("mint_or_refiner") or ""),
        denomination=str(candidate.get("denomination") or ""),
        series=str(candidate.get("series") or candidate.get("set_name") or ""),
        notes=str(candidate.get("notes") or ""),
        grading_service=str(candidate.get("grading_service") or ""),
        attributes={
            "card_game": candidate.get("card_game") or "",
            "team": candidate.get("team") or "",
            "card_year": candidate.get("year") or "",
        },
    )
    result = classify_item_deterministic(stub)
    if result.taxonomy_segments:
        return result.taxonomy_segments
    return taxonomy_segments_for_sort(stub, result.sort_category, result.sort_subcategory)


def _contains_any(haystack: str, needles: tuple[str, ...]) -> bool:
    return any(n in haystack for n in needles)


def _determine_sort_category(item: CollectionItem) -> str:
    cat = (item.category or "").upper()
    if cat in (
        CollectionItem.SortCategory.COIN,
        CollectionItem.SortCategory.PAPER,
        CollectionItem.SortCategory.BAR,
        CollectionItem.SortCategory.ROUND,
        CollectionItem.SortCategory.CARD,
    ):
        return cat

    grading = (item.grading_service or "").upper()
    attrs = item.attributes if isinstance(item.attributes, dict) else {}
    card_game = str(attrs.get("card_game") or "").strip()
    coin_text = " ".join(
        filter(None, [item.title, item.denomination, item.series, item.notes])
    ).lower()
    looks_like_coin = any(
        tok in coin_text
        for tok in (
            "cent",
            "penny",
            "nickel",
            "dime",
            "quarter",
            "dollar",
            "wheat",
            "jefferson",
            "lincoln",
            "roosevelt",
            "washington",
            "sacagawea",
            "5c",
            "10c",
            "25c",
        )
    )
    # SGC/PSA also grade coins — don't route a Jefferson nickel to Trading Cards.
    if card_game or (
        grading in CollectionItem.CARD_GRADING_SERVICES
        and not looks_like_coin
        and (item.category or "").upper() not in {CollectionItem.Category.COIN, CollectionItem.Category.SLAB}
    ):
        return CollectionItem.SortCategory.CARD

    if cat == CollectionItem.Category.SLAB and grading in (
        CollectionItem.GradingService.PMG,
        CollectionItem.GradingService.PCGS_BANKNOTE,
    ):
        return CollectionItem.SortCategory.PAPER

    text = " ".join(
        filter(None, [item.title, item.denomination, item.series, item.notes])
    ).lower()

    if _contains_any(text, CARD_KEYWORDS):
        return CollectionItem.SortCategory.CARD
    if _contains_any(text, PAPER_KEYWORDS):
        return CollectionItem.SortCategory.PAPER
    if _contains_any(text, BAR_KEYWORDS):
        return CollectionItem.SortCategory.BAR
    if _contains_any(text, ROUND_KEYWORDS):
        return CollectionItem.SortCategory.ROUND

    if cat in (CollectionItem.Category.SLAB, CollectionItem.Category.FLIPPER):
        return CollectionItem.SortCategory.COIN

    if _contains_any(text, COIN_KEYWORDS) or grading in (
        CollectionItem.GradingService.PCGS,
        CollectionItem.GradingService.NGC,
        CollectionItem.GradingService.CACG,
        CollectionItem.GradingService.ANACS,
        CollectionItem.GradingService.ICG,
        CollectionItem.GradingService.SEGS,
    ):
        return CollectionItem.SortCategory.COIN

    return CollectionItem.SortCategory.OTHER


def _normalize_country_or_era(item: CollectionItem) -> str:
    raw_country = (item.country or "").strip()
    combined = " ".join(
        filter(None, [raw_country, item.title, item.series, item.denomination, item.year])
    ).lower()

    if _contains_any(combined, ANCIENT_KEYWORDS) or ANCIENT_YEAR_RE.search(item.year or ""):
        return "Ancient"

    if raw_country:
        key = raw_country.lower().strip()
        if key in COUNTRY_ALIASES:
            return COUNTRY_ALIASES[key]
        return raw_country.title() if raw_country.islower() or raw_country.isupper() else raw_country

    for hints, country_name in SERIES_COUNTRY_HINTS:
        if _contains_any(combined, hints):
            return country_name

    return "Uncategorized"


def _normalize_mint_or_pourer(item: CollectionItem) -> str:
    raw_mint = (item.mint_or_refiner or "").strip()
    combined = " ".join(filter(None, [raw_mint, item.title, item.series])).lower()

    for aliases, canonical in REFINER_ALIASES:
        if _contains_any(combined, aliases):
            return canonical

    if raw_mint:
        return raw_mint.title() if raw_mint.islower() or raw_mint.isupper() else raw_mint

    if _contains_any(combined, POURED_KEYWORDS):
        return "Hand-Poured"

    return "Uncategorized"


def _normalize_card_franchise(item: CollectionItem) -> str:
    attrs = item.attributes if isinstance(item.attributes, dict) else {}
    raw_game = str(attrs.get("card_game") or "").strip()
    combined = " ".join(
        filter(
            None,
            [raw_game, item.title, item.series, str(attrs.get("set_name") or ""), item.notes],
        )
    ).lower()

    for aliases, canonical in CARD_FRANCHISE_ALIASES:
        if _contains_any(combined, aliases):
            return canonical

    return "Other Cards"


def _sort_result(item: CollectionItem, sort_cat: str, subcat: str) -> SortResult:
    segments = taxonomy_segments_for_sort(item, sort_cat, subcat)
    return SortResult(
        sort_category=sort_cat,
        sort_subcategory=subcat,
        taxonomy_segments=segments,
    )


def classify_item_deterministic(item: CollectionItem) -> SortResult:
    """Classify an item into canonical sort_category and sort_subcategory using local rules."""
    # Tier 0: Static collectible reference catalog matching
    item_text = " ".join(filter(None, [item.title, item.series, item.notes]))
    if item_text.strip():
        ref_match = match_static_reference(
            item_text,
            hints={
                "year": item.year,
                "grading_service": item.grading_service,
                "denomination": item.denomination,
                "serial_number": item.serial_number,
            },
        )
        if ref_match and ref_match.get("candidate"):
            cand = ref_match["candidate"]
            cand_cat = cand.get("category", "")
            if cand_cat == "CARD":
                sub = cand.get("series") or _normalize_card_franchise(item)
                return _sort_result(item, CollectionItem.SortCategory.CARD, sub)
            if cand_cat == "PAPER":
                sub = cand.get("country") or "United States"
                return _sort_result(item, CollectionItem.SortCategory.PAPER, sub)
            if cand_cat in ("BAR", "ROUND"):
                sub = cand.get("mint_or_refiner") or _normalize_mint_or_pourer(item)
                return _sort_result(item, cand_cat, sub)
            if cand_cat in ("COIN", "SLAB"):
                sub = cand.get("country") or _normalize_country_or_era(item)
                return _sort_result(item, CollectionItem.SortCategory.COIN, sub)

    sort_cat = _determine_sort_category(item)
    if sort_cat in (CollectionItem.SortCategory.COIN, CollectionItem.SortCategory.PAPER):
        subcat = _normalize_country_or_era(item)
    elif sort_cat in (CollectionItem.SortCategory.BAR, CollectionItem.SortCategory.ROUND):
        subcat = _normalize_mint_or_pourer(item)
    elif sort_cat == CollectionItem.SortCategory.CARD:
        subcat = _normalize_card_franchise(item)
    else:
        subcat = _normalize_country_or_era(item)
        if subcat == "Uncategorized":
            subcat = _normalize_mint_or_pourer(item)
    return _sort_result(item, sort_cat, subcat)


def _get_workspace_ollama_config(workspace_id: Any) -> tuple[str | None, str]:
    ws = Workspace.objects.select_related("owner").filter(id=workspace_id).first()
    if ws is None:
        return None, "llama3.2"
    url = resolve_workspace_secret(ws, ProviderCredential.Provider.OLLAMA_URL).strip().rstrip("/")
    model = (
        resolve_workspace_secret(ws, ProviderCredential.Provider.OLLAMA_MODEL).strip()
        or "llama3.2"
    )
    return (url or None, model)


def _classify_with_local_ollama(
    item: CollectionItem, base_url: str, model: str, sort_cat: str
) -> str | None:
    """Ask a locally hosted Ollama instance for country/era or mint/pourer when rules yield Uncategorized."""
    target_kind = (
        "country or 'Ancient'"
        if sort_cat in (CollectionItem.SortCategory.COIN, CollectionItem.SortCategory.PAPER)
        else "mint, refiner, or pourer name (or 'Hand-Poured')"
    )
    prompt = (
        f"Classify this collectible item's {target_kind}. "
        "Reply with ONLY a JSON object: {\"subcategory\": \"<value or Uncategorized>\"}.\n"
        f"Title: {item.title}\n"
        f"Category: {item.category}\n"
        f"Country: {item.country}\n"
        f"Mint/Refiner: {item.mint_or_refiner}\n"
        f"Series: {item.series}\n"
        f"Year: {item.year}\n"
        f"Denomination: {item.denomination}"
    )
    try:
        safe_base = validate_ollama_url(base_url)
        with httpx.Client(timeout=5.0) as client:
            resp = client.post(
                f"{safe_base}/api/generate",
                json={
                    "model": model,
                    "prompt": prompt,
                    "stream": False,
                    "think": False,
                    "format": "json",
                    "options": {"temperature": 0.1, "num_predict": 64},
                },
            )
            resp.raise_for_status()
            raw = resp.json().get("response", "").strip()
            parsed = json.loads(raw)
            sub = str(parsed.get("subcategory", "")).strip()
            if sub and sub.lower() not in ("unknown", "none", "n/a", "uncategorized"):
                return sub[:120]
    except Exception as exc:
        logger.debug("Local Ollama auto-sort fallback skipped/failed for item %s: %s", item.id, exc)
    return None


def classify_and_save_item(item_id: Any, *, use_ollama: bool = True) -> bool:
    """Run auto-sort for a single item if unpinned, returning True if updated."""
    item = CollectionItem.objects.select_related("workspace").filter(id=item_id).first()
    if not item or item.sort_override:
        return False

    result = classify_item_deterministic(item)
    subcat = result.sort_subcategory
    segments = list(result.taxonomy_segments)

    if subcat == "Uncategorized" and use_ollama:
        ollama_url, ollama_model = _get_workspace_ollama_config(item.workspace_id)
        if ollama_url:
            ollama_sub = _classify_with_local_ollama(
                item, ollama_url, ollama_model, result.sort_category
            )
            if ollama_sub:
                subcat = ollama_sub
                segments = list(
                    taxonomy_segments_for_sort(item, result.sort_category, subcat)
                )

    item.sort_category = result.sort_category
    item.sort_subcategory = subcat
    item.sort_updated_at = timezone.now()
    update_fields = ["sort_category", "sort_subcategory", "sort_updated_at", "updated_at"]
    if segments:
        node = ensure_path(segments, grounded=False)
        if node is not None:
            apply_assignment(item, assignment_from_node(node), override=False)
            update_fields.extend(["taxonomy_node", "taxonomy_path"])
    item.save(update_fields=update_fields)
    return True


@shared_task(
    name="catalog.classify_item_task",
    acks_late=True,
    reject_on_worker_lost=True,
    soft_time_limit=120,
    time_limit=150,
    retry_backoff=True,
    max_retries=3,
)
def classify_item_task(item_id: str) -> bool:
    return classify_and_save_item(item_id)


@shared_task(
    name="catalog.resort_workspace_task",
    acks_late=True,
    reject_on_worker_lost=True,
    soft_time_limit=120,
    time_limit=150,
    retry_backoff=True,
    max_retries=3,
)
def resort_workspace_task(workspace_id: str) -> int:
    item_ids = list(
        CollectionItem.objects.filter(workspace_id=workspace_id, sort_override=False).values_list(
            "id", flat=True
        )
    )
    updated = 0
    for iid in item_ids:
        if classify_and_save_item(iid, use_ollama=False):
            updated += 1
    return updated


def _dispatch_background(fn, *args) -> None:
    """Enqueue Celery task (or execute synchronously when CELERY_TASK_ALWAYS_EAGER=True)."""
    from django.conf import settings

    if getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):
        fn(*args)
        return
    try:
        fn.delay(*args)
    except Exception as exc:
        logger.warning("Celery dispatch failed for %s: %s", getattr(fn, "name", fn), exc)


def enqueue_item_auto_sort(item: CollectionItem, *, force: bool = False) -> None:
    """Schedule background auto-sort for an item if workspace allows and item is unpinned."""
    if item.sort_override:
        return
    if not force and not getattr(item.workspace, "auto_sort_enabled", True):
        return

    item_id = str(item.id)
    transaction.on_commit(lambda: _dispatch_background(classify_item_task, item_id))


def enqueue_workspace_resort(workspace_id: Any) -> int:
    """Schedule background re-sort for all unpinned items in a workspace. Returns count queued."""
    count = CollectionItem.objects.filter(
        workspace_id=workspace_id, sort_override=False
    ).count()
    ws_id = str(workspace_id)
    transaction.on_commit(lambda: _dispatch_background(resort_workspace_task, ws_id))
    return count
