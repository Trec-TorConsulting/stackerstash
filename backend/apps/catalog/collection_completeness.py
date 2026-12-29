"""Collection completeness engine over static packs + global learnings."""

from __future__ import annotations

import logging
import re
from collections import Counter
from typing import Any

from apps.catalog.collection_learning import (
    lookup_learning,
    set_cache_key,
    write_set_learning,
)
from apps.catalog.collection_models import CollectionLearning, CollectionPack, CollectionPackSlot
from apps.catalog.models import CollectionItem

logger = logging.getLogger(__name__)


def _norm(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", _norm(s)).strip("-")


def _item_matches_slot(item: CollectionItem, criteria: dict[str, Any]) -> bool:
    if not criteria:
        return False
    year = criteria.get("year")
    if year is not None and str(item.year or "") != str(year):
        return False
    mint = criteria.get("mint_mark")
    if mint is not None and _norm(item.mint_mark) != _norm(str(mint)):
        return False
    series = criteria.get("series")
    if series and _norm(series) not in _norm(item.series) and _norm(series) not in _norm(item.title):
        return False
    denomination = criteria.get("denomination")
    if denomination and _norm(denomination) not in _norm(getattr(item, "denomination", None) or item.title):
        return False
    card_number = criteria.get("card_number")
    if card_number is not None and str(card_number) not in _norm(item.title) and str(card_number) not in _norm(item.series):
        return False
    set_code = criteria.get("set_code")
    if set_code and _norm(set_code) not in _norm(item.series) and _norm(set_code) not in _norm(item.title):
        return False
    label_match = criteria.get("label_match") or criteria.get("label")
    if label_match and _norm(str(label_match)) not in _norm(item.title) and year is None and mint is None:
        return False
    return True


def _infer_set_keys_for_item(item: CollectionItem) -> list[str]:
    keys: list[str] = []
    series = (item.series or "").strip()
    if series:
        keys.append(_slug(series))
    # Slabs map via underlying identity title/series
    if item.category == CollectionItem.Category.SLAB and series:
        keys.append(_slug(series))
    title = _norm(item.title)
    for pack in CollectionPack.objects.all().only("set_key", "match_criteria_json", "name"):
        crit = pack.match_criteria_json or {}
        series_c = crit.get("series")
        if series_c and _norm(series_c) in title:
            keys.append(pack.set_key)
        elif _norm(pack.name) in title:
            keys.append(pack.set_key)
    # Learning item→set
    from apps.catalog.collection_learning import item_cache_key, item_fingerprint

    fp = item_fingerprint(
        {
            "category": item.category,
            "series": item.series,
            "year": item.year,
            "mint_mark": item.mint_mark,
            "denomination": item.denomination,
        }
    )
    learn = CollectionLearning.objects.filter(cache_key=item_cache_key(fp)).first()
    if learn and learn.set_key:
        keys.append(learn.set_key)
    # dedupe
    seen: set[str] = set()
    out: list[str] = []
    for k in keys:
        if k and k not in seen:
            seen.add(k)
            out.append(k)
    return out


def _slots_for_set(set_key: str) -> tuple[list[dict[str, Any]], str, str]:
    """Return (slots, source, coverage_tier)."""
    pack = CollectionPack.objects.filter(set_key=set_key).prefetch_related("slots").first()
    if pack:
        slots = [
            {
                "slot_key": s.slot_key,
                "label": s.label,
                "match_criteria": s.match_criteria_json or {},
            }
            for s in pack.slots.all()
        ]
        return slots, "static", pack.coverage_tier
    learn = lookup_learning(set_key=set_key)
    if learn and isinstance(learn.payload_json, dict):
        slots = learn.payload_json.get("slots") or []
        return list(slots), "learning", "CORE"
    return [], "unknown", "CATALOG_LIMITED"


def _majority_condition(items: list[CollectionItem]) -> str | None:
    grades = [(_norm(i.grade) or _norm(getattr(i, "condition", None))) for i in items]
    grades = [g for g in grades if g]
    if not grades:
        return None
    common, count = Counter(grades).most_common(1)[0]
    if count * 2 > len(items) and common:
        return common
    return None


def build_collection_completeness(
    workspace,
    *,
    allow_byok_learning: bool = False,
    retry_unknown: bool = False,
) -> dict[str, Any]:
    items = list(
        CollectionItem.objects.filter(workspace=workspace)
        .exclude(status=CollectionItem.Status.SOLD)
        .exclude(ownership_type=CollectionItem.OwnershipType.CONSIGNED_IN)
    )
    started: dict[str, list[CollectionItem]] = {}
    for item in items:
        for key in _infer_set_keys_for_item(item):
            started.setdefault(key, []).append(item)

    collections: list[dict[str, Any]] = []
    unknown_sets: list[str] = []

    for set_key, owned_items in started.items():
        slots, source, coverage = _slots_for_set(set_key)
        if not slots:
            unknown_sets.append(set_key)
            collections.append(
                {
                    "set_key": set_key,
                    "name": set_key.replace("-", " ").title(),
                    "owned": len(owned_items),
                    "total": 0,
                    "progress": 0.0,
                    "missing": [],
                    "status": "unknown_gaps",
                    "source": source,
                    "coverage_tier": coverage,
                    "condition_cue": None,
                }
            )
            continue

        pack = CollectionPack.objects.filter(set_key=set_key).first()
        condition_cue = None
        if pack and pack.supports_condition_cues:
            condition_cue = _majority_condition(owned_items)

        owned_keys: set[str] = set()
        missing: list[dict[str, str]] = []
        for slot in slots:
            criteria = slot.get("match_criteria") or slot.get("match_criteria_json") or {}
            label = str(slot.get("label") or slot.get("slot_key") or "")
            slot_key = str(slot.get("slot_key") or label)
            matched = any(_item_matches_slot(it, criteria) for it in owned_items)
            if not matched and criteria.get("label"):
                matched = any(_norm(criteria["label"]) in _norm(it.title) for it in owned_items)
            if matched:
                owned_keys.add(slot_key)
            else:
                missing.append({
                    "slot_key": slot_key,
                    "label": label,
                    "slot_tier": str(slot.get("slot_tier") or criteria.get("slot_tier") or "COMMON"),
                })

        total = len(slots)
        owned_n = len(owned_keys)
        progress = round(owned_n / total, 4) if total else 0.0
        status = "complete" if owned_n >= total else "partial"
        if coverage == CollectionPack.CoverageTier.CATALOG_LIMITED:
            status = "catalog_limited" if status != "complete" else status

        collections.append(
            {
                "set_key": set_key,
                "name": (pack.name if pack else set_key.replace("-", " ").title()),
                "owned": owned_n,
                "total": total,
                "progress": progress,
                "missing": missing,
                "status": status,
                "source": source,
                "coverage_tier": coverage,
                "condition_cue": condition_cue,
            }
        )

    # BYOK learning for unknown sets (once); warm cache for next caller
    if allow_byok_learning and unknown_sets:
        for set_key in list(unknown_sets):
            if not retry_unknown and CollectionLearning.objects.filter(cache_key=set_cache_key(set_key)).exists():
                continue
            # Placeholder structured learning without multimodal call in unit path:
            # real BYOK AI hook is optional; tests inject via write_set_learning.
            # Here we only attempt if a callable provider is configured.
            learned = _try_byok_set_learning(workspace, set_key, started.get(set_key) or [])
            if learned:
                # refresh that collection entry
                collections = [c for c in collections if c["set_key"] != set_key]
                slots, source, coverage = _slots_for_set(set_key)
                owned_items = started.get(set_key) or []
                owned_keys = set()
                missing = []
                for slot in slots:
                    criteria = slot.get("match_criteria") or {}
                    label = str(slot.get("label") or "")
                    slot_key = str(slot.get("slot_key") or label)
                    if any(_item_matches_slot(it, criteria) for it in owned_items):
                        owned_keys.add(slot_key)
                    else:
                        missing.append({"slot_key": slot_key, "label": label})
                total = len(slots)
                owned_n = len(owned_keys)
                collections.append(
                    {
                        "set_key": set_key,
                        "name": set_key.replace("-", " ").title(),
                        "owned": owned_n,
                        "total": total,
                        "progress": round(owned_n / total, 4) if total else 0.0,
                        "missing": missing,
                        "status": "partial" if owned_n < total else "complete",
                        "source": source,
                        "coverage_tier": coverage,
                        "condition_cue": None,
                    }
                )

    collections.sort(key=lambda c: (-c["progress"], c["name"]))
    return {
        "collections": collections,
        "started_count": len(collections),
        "unknown_set_keys": unknown_sets,
    }


def _try_byok_set_learning(workspace, set_key: str, owned_items: list[CollectionItem]) -> bool:
    """Invoke BYOK AI once for unknown set; returns True if cache written.

    Uses apps.vision learning hook when available; otherwise no-op (unknown stays).
    """
    try:
        from apps.catalog.collection_byok import learn_set_checklist_with_byok
    except ImportError:
        return False
    try:
        slots = learn_set_checklist_with_byok(workspace, set_key, owned_items)
    except Exception:
        return False
    if not slots:
        return False
    write_set_learning(set_key, slots, confidence=0.9, category="COIN")
    return True


# Preferred set_key aliases for stable completeness matching / tests.
_SERIES_SET_KEYS: dict[str, str] = {
    "Lincoln Wheat Cent": "lincoln-wheat-cents",
    "Lincoln Memorial Cent": "lincoln-memorial-cents",
    "Lincoln Shield Cent": "lincoln-shield-cents",
    "Morgan Dollar": "morgan-dollars",
    "Peace Dollar": "peace-dollars",
    "American Silver Eagle": "american-silver-eagle",
    "American Gold Eagle": "american-gold-eagle",
    "Buffalo Nickel": "buffalo-nickels",
    "Mercury Dime": "mercury-dimes",
    "Roosevelt Dime": "roosevelt-dimes",
    "Standing Liberty Quarter": "standing-liberty-quarters",
    "Washington Quarter": "washington-quarters",
    "50 State Quarters": "state-quarters",
    "Walking Liberty Half Dollar": "walking-liberty-halves",
    "Franklin Half Dollar": "franklin-halves",
    "Kennedy Half Dollar": "kennedy-halves",
    "Jefferson Nickel": "jefferson-nickels",
    "Indian Head Cent": "indian-head-cents",
    "Canadian Silver Maple Leaf": "ca-silver-maple-leaf",
    "Mexican Libertad": "mx-libertad",
    "Krugerrand": "krugerrand",
    "Britannia Silver": "uk-britannia-silver",
    "Vienna Philharmonic Silver": "at-philharmonic-silver",
}


def _packs_dir():
    from pathlib import Path

    from django.conf import settings

    return Path(settings.BASE_DIR) / "apps" / "catalog" / "fixtures" / "reference" / "packs"


def _slots_from_numismatic_rows(rows: list[dict[str, Any]], series_name: str) -> list[dict[str, Any]]:
    slots: list[dict[str, Any]] = []
    seen: set[str] = set()
    for r in rows:
        if (r.get("extra_specs") or {}).get("type_row"):
            continue
        if (r.get("extra_specs") or {}).get("constitutional"):
            continue
        if r.get("series") != series_name:
            continue
        year = r.get("year_start")
        if year is None:
            continue
        marks = r.get("valid_mint_marks") or [""]
        mint = marks[0] if marks else ""
        # Prefer mint from ref_key / title when multi
        title = r.get("title") or ""
        for m in ("CC", "O", "S", "D", "P", "W"):
            if f"-{m}" in title or title.endswith(f" {m}"):
                mint = m
                break
        slot_key = f"{year}-{mint.lower() or 'p'}"
        if "vdb" in _norm(title):
            slot_key = f"{year}-vdb" if not mint else f"{year}-{mint.lower()}-vdb"
        if slot_key in seen:
            continue
        seen.add(slot_key)
        label = f"{year}-{mint}" if mint else str(year)
        if "vdb" in _norm(title):
            label = f"{label} VDB"
        slots.append(
            {
                "slot_key": slot_key[:120],
                "label": label[:200],
                "year": str(year),
                "mint_mark": mint,
                "series": series_name,
            }
        )
    slots.sort(key=lambda s: (s.get("year") or "", s.get("mint_mark") or "", s["slot_key"]))
    return slots


def _load_series_slots_from_fixture_packs() -> dict[str, list[dict[str, Any]]]:
    """Build series → slots from on-disk numismatic JSON packs (no DB required)."""
    import json
    from collections import defaultdict

    packs_dir = _packs_dir()
    by_series: dict[str, list[dict[str, Any]]] = defaultdict(list)
    if not packs_dir.exists():
        return {}
    for path in sorted(packs_dir.rglob("*.json")):
        if path.name in {"manifest.json"} or path.name.startswith("_"):
            continue
        if "numismatics" not in path.parts:
            continue
        try:
            rows = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.debug("Skipping unreadable numismatics pack %s: %s", path, exc)
            continue
        if not isinstance(rows, list):
            continue
        for r in rows:
            if not isinstance(r, dict):
                continue
            series = (r.get("series") or "").strip()
            if not series:
                continue
            by_series[series].append(r)
    return {series: _slots_from_numismatic_rows(rows, series) for series, rows in by_series.items() if rows}


def _load_series_slots_from_db() -> dict[str, list[dict[str, Any]]]:
    from collections import defaultdict

    from apps.catalog.reference_models import StaticNumismaticSpec

    by_series: dict[str, list[dict[str, Any]]] = defaultdict(list)
    qs = StaticNumismaticSpec.objects.exclude(series="").values(
        "ref_key",
        "title",
        "series",
        "year_start",
        "valid_mint_marks",
        "extra_specs",
        "item_kind",
    )
    for r in qs.iterator():
        extra = r.get("extra_specs") or {}
        if extra.get("type_row") or extra.get("constitutional"):
            continue
        by_series[r["series"]].append(r)
    return {series: _slots_from_numismatic_rows(rows, series) for series, rows in by_series.items() if rows}


def _category_for_series(series: str, item_kind_hint: str = "") -> str:
    s = series.lower()
    if "goldback" in s:
        return CollectionPack.Category.PAPER
    if "eagle" in s or "maple" in s or "libertad" in s or "krugerrand" in s or "britannia" in s or "philharmonic" in s:
        return CollectionPack.Category.BULLION
    if item_kind_hint == "BULLION":
        return CollectionPack.Category.BULLION
    return CollectionPack.Category.COIN


def _upsert_pack(
    *,
    set_key: str,
    name: str,
    category: str,
    match_criteria: dict[str, Any],
    slots: list[dict[str, Any]],
    supports_condition_cues: bool = True,
) -> bool:
    pack, was_created = CollectionPack.objects.update_or_create(
        set_key=set_key,
        defaults={
            "name": name,
            "category": category,
            "coverage_tier": CollectionPack.CoverageTier.CORE,
            "provenance": CollectionPack.Provenance.SEEDED,
            "match_criteria_json": match_criteria,
            "supports_condition_cues": supports_condition_cues,
        },
    )
    pack.slots.all().delete()
    for i, slot in enumerate(slots):
        criteria = {k: v for k, v in slot.items() if k not in ("slot_key", "label", "slot_tier")}
        tier = str(slot.get("slot_tier") or ("KEY_DATE" if slot.get("is_key_date") else "COMMON")).upper()
        if tier not in {"KEY_DATE", "SEMI_KEY", "COMMON", "VARIETY"}:
            tier = "COMMON"
        CollectionPackSlot.objects.create(
            pack=pack,
            position=i + 1,
            slot_key=str(slot["slot_key"])[:120],
            label=str(slot["label"])[:200],
            slot_tier=tier,
            match_criteria_json=criteria,
        )
    return was_created


def load_corpus_set_templates() -> list[dict[str, Any]]:
    """Load published collection set templates from compiled collector_sets chunk."""
    from apps.catalog.corpus_runtime import load_compiled_chunk

    return load_compiled_chunk("collector_sets")


def seed_core_collection_packs() -> int:
    """Idempotent CORE seeds: full checklists derived from static identify packs/DB."""
    created = 0
    active_set_keys: set[str] = set()
    for row in load_corpus_set_templates():
        set_id = str(row.get("set_id") or "").strip()
        set_name = str(row.get("set_name") or row.get("name") or set_id).strip()
        if not set_id or not set_name:
            continue
        set_key = f"corpus-{_slug(set_id)}"
        active_set_keys.add(set_key)
        cat_raw = str(row.get("category") or row.get("asset_class") or "COIN").upper()
        cat = (
            CollectionPack.Category.PAPER
            if "PAPER" in cat_raw or "NOTE" in cat_raw
            else (CollectionPack.Category.CARD if "CARD" in cat_raw else CollectionPack.Category.COIN)
        )
        if _upsert_pack(
            set_key=set_key,
            name=set_name[:120],
            category=cat,
            match_criteria={"series": set_name},
            slots=[{"slot_key": _slug(set_id), "label": set_name}],
            supports_condition_cues=False,
        ):
            created += 1
    series_slots = _load_series_slots_from_db()
    if not series_slots or sum(len(v) for v in series_slots.values()) < 50:
        # Prefer fixtures when DB corpus is empty/demo-scale
        fixture_slots = _load_series_slots_from_fixture_packs()
        if fixture_slots:
            series_slots = fixture_slots

    for series, slots in sorted(series_slots.items()):
        if len(slots) < 2:
            continue
        set_key = _SERIES_SET_KEYS.get(series) or _slug(series)
        active_set_keys.add(set_key)
        # Stable alias for wheat matching used by vault items / tests
        match_series = series
        if series == "Lincoln Wheat Cent":
            match_series = "Lincoln Wheat"
        was = _upsert_pack(
            set_key=set_key,
            name=series,
            category=_category_for_series(series),
            match_criteria={"series": match_series},
            slots=slots,
            supports_condition_cues=True,
        )
        if was:
            created += 1

    # Official Goldback denominations (1/4 through 100 — no 20 Goldback exists)
    gb_slots = [
        {
            "slot_key": d.replace("/", "-"),
            "label": f"{d} Goldback",
            "denomination": d,
            "series": "Goldback",
            "slot_tier": "KEY_DATE" if d in ("50", "100") else "COMMON",
        }
        for d in ("1/4", "1/2", "1", "2", "5", "10", "25", "50", "100")
    ]
    active_set_keys.add("goldbacks")
    if _upsert_pack(
        set_key="goldbacks",
        name="Goldbacks",
        category=CollectionPack.Category.PAPER,
        match_criteria={"series": "Goldback"},
        slots=gb_slots,
        supports_condition_cues=False,
    ):
        created += 1

    # Frack / fractional aurum checklist
    frack_slots = [
        {"slot_key": "1-1000", "label": "1/1000 oz Frack", "label_match": "1/1000"},
        {"slot_key": "1-100", "label": "1/100 oz Frack", "label_match": "1/100"},
        {"slot_key": "1-50", "label": "1/50 oz Frack", "label_match": "1/50"},
        {"slot_key": "1-20", "label": "1/20 oz Frack", "label_match": "1/20"},
        {"slot_key": "1-10", "label": "1/10 oz Frack", "label_match": "1/10"},
    ]
    active_set_keys.add("frack-aurum")
    if _upsert_pack(
        set_key="frack-aurum",
        name="Frack / Aurum",
        category=CollectionPack.Category.FRACK,
        match_criteria={"series": "Frack"},
        slots=frack_slots,
        supports_condition_cues=False,
    ):
        created += 1

    # Card packs from StaticCardSpec non-index rows when present
    try:
        from collections import defaultdict

        from apps.catalog.reference_models import StaticCardSpec

        by_set: dict[tuple[str, str], list] = defaultdict(list)
        for c in StaticCardSpec.objects.exclude(card_number__iexact="SET_INDEX").exclude(card_number=""):
            key = (c.set_code or c.set_name, c.card_game)
            by_set[key].append(c)
        for (set_code, game), cards in by_set.items():
            if len(cards) < 5:
                continue
            slots = []
            for c in sorted(cards, key=lambda x: x.card_number):
                slots.append(
                    {
                        "slot_key": str(c.card_number),
                        "label": f"{c.card_name} #{c.card_number}"[:200],
                        "card_number": str(c.card_number),
                        "set_code": c.set_code or set_code,
                    }
                )
            sk = _slug(f"{game}-{set_code}")[:120]
            active_set_keys.add(sk)
            if _upsert_pack(
                set_key=sk,
                name=f"{game} {cards[0].set_name}",
                category=CollectionPack.Category.CARD,
                match_criteria={"set_code": set_code, "series": cards[0].set_name},
                slots=slots,
                supports_condition_cues=False,
            ):
                created += 1
    except Exception as exc:
        logger.debug("Skipping StaticCardSpec pack seeding: %s", exc)

    # Minimal Pokémon Base fallback if no card rows yet (keeps category covered)
    if not CollectionPack.objects.filter(category=CollectionPack.Category.CARD).exists():
        active_set_keys.add("pokemon-base")
        if _upsert_pack(
            set_key="pokemon-base",
            name="Pokémon Base Set",
            category=CollectionPack.Category.CARD,
            match_criteria={"set_code": "base1", "series": "Base"},
            slots=[
                {"slot_key": "4", "label": "Charizard #4", "card_number": "4", "set_code": "base1"},
                {"slot_key": "25", "label": "Pikachu #25", "card_number": "25", "set_code": "base1"},
            ],
            supports_condition_cues=False,
        ):
            created += 1

    # Prune stale SEEDED packs derived from retracted records (leave LEARNED/user packs untouched).
    CollectionPack.objects.filter(provenance=CollectionPack.Provenance.SEEDED).exclude(
        set_key__in=active_set_keys
    ).delete()

    return created
