"""Cross-slab unified scoring, slot auto-matching, album evaluation and the "What If?" simulator.

Scoring (transparent, per slot)::

    slot_score = grade_points * slot.weight + bonus
    grade_points: 1-70 for coins/notes; trading-card grades (1-10) are scaled x7
    bonus: +1.0 CAC, +1.0 EPQ/PPQ (slabbed items only); RAW items get no bonus (labeled "Raw Est.")

Every grading service (PCGS, NGC, CACG, ANACS, PMG, PSA, BGS, CGC, ... and RAW) is scored on the same
scale, so mixed-slab albums are never penalised or excluded for the grader that holds the coin.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import transaction

from apps.catalog.models import CollectionItem

from .models import AlbumSlotAssignment, UserAlbumSet, WantListItem

CAC_BONUS = 1.0
EPQ_BONUS = 1.0
CARD_GRADE_SCALE = 7.0
RAW_LABEL = "Raw Est."

MATCHABLE_STATUSES = (
    CollectionItem.Status.IN_COLLECTION,
    CollectionItem.Status.FOR_SALE,
    CollectionItem.Status.FOR_TRADE,
)

_RAW_SERVICES = {"", "NONE"}

# Word-based raw grade estimates when no numeric grade is available (checked longest-first).
_WORD_GRADES: list[tuple[str, float]] = [
    ("ABOUT UNCIRCULATED", 55),
    ("EXTREMELY FINE", 45),
    ("EXTRA FINE", 45),
    ("VERY FINE", 30),
    ("VERY GOOD", 8),
    ("ABOUT GOOD", 3),
    ("UNCIRCULATED", 63),
    ("GEM", 65),
    ("FINE", 12),
    ("GOOD", 4),
    ("FAIR", 2),
    ("POOR", 1),
    ("BU", 63),
    ("UNC", 63),
    ("MS", 63),
    ("AU", 55),
    ("XF", 45),
    ("EF", 45),
    ("VF", 30),
    ("VG", 8),
    ("AG", 3),
    ("FR", 2),
    ("PO", 1),
    ("F", 12),
    ("G", 4),
]

_NUM_RE = re.compile(r"(\d{1,2}(?:\.\d)?)")
_YEAR_RE = re.compile(r"(?<!\d)(1[5-9]\d{2}|20\d{2})(?!\d)")
_TITLE_MINT_RE = re.compile(r"(?<!\d)(?:1[5-9]\d{2}|20\d{2})\s*-?\s*(CC|[PDSOW])(?![A-Za-z])")
_CAC_RE = re.compile(r"\bCAC\b", re.IGNORECASE)
_EPQ_RE = re.compile(r"\b(?:EPQ|PPQ)\b", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Normalisation helpers
# ---------------------------------------------------------------------------


def item_family(item: CollectionItem) -> str:
    """`CARD`, `PAPER`, `COIN`, or `OTHER` (bars/rounds/etc. never fill album slots)."""
    if item.is_card_item:
        return "CARD"
    if item.category == CollectionItem.Category.PAPER or item.sort_category == CollectionItem.SortCategory.PAPER:
        return "PAPER"
    if item.category in (
        CollectionItem.Category.COIN,
        CollectionItem.Category.SLAB,
        CollectionItem.Category.FLIPPER,
    ):
        return "COIN"
    return "OTHER"


def extract_year(value: Any) -> int | None:
    m = _YEAR_RE.search(str(value or ""))
    return int(m.group(1)) if m else None


def normalize_mint(item_mint: str, title: str = "") -> str:
    mint = (item_mint or "").strip().upper()
    if not mint:
        m = _TITLE_MINT_RE.search(title or "")
        mint = m.group(1).upper() if m else ""
    return mint or "P"


def denomination_key(text: str, family: str) -> str:
    t = (text or "").lower()
    if not t.strip():
        return ""
    if family == "PAPER":
        m_gb = re.search(r"(\d+(?:/\d+)?)\s*goldbacks?\b", t)
        if m_gb:
            return f"{m_gb.group(1)}_goldback"
        m = re.search(r"\$\s*(\d+)", t) or re.search(r"(\d+)\s*(?:dollar|usd)", t)
        if m:
            return f"${int(m.group(1))}"
        words = {"one": "$1", "two": "$2", "five": "$5", "ten": "$10", "twenty": "$20", "fifty": "$50", "hundred": "$100"}
        for word, key in words.items():
            if re.search(rf"\b{word}\b", t):
                return key
        return ""
    if re.search(r"half[\s-]*cent|\b1/2\s*c(?:ent)?\b", t):
        return "half_cent"
    if re.search(r"twenty[\s-]*cents?|\b20\s*c(?:ents?)?\b", t):
        return "twenty_cent"
    if re.search(r"double\s*eagle|\$\s*20\b|\b20\s*dollars?\b", t):
        return "gold_20"
    if re.search(r"\$\s*10\b|\b10\s*dollars?\b", t):
        return "gold_10"
    if re.search(r"half\s*eagle|\$\s*5\b|\b5\s*dollars?\b", t):
        return "gold_5"
    if re.search(r"\$\s*3\b|\b3\s*dollars?\b", t):
        return "gold_3"
    if re.search(r"quarter\s*eagle|\$\s*2\.50\b|\b2\.50\s*dollars?\b", t):
        return "gold_2_50"
    if re.search(r"half\s*dollar|\b50\s*c(?:ents?)?\b", t):
        return "half_dollar"
    if re.search(r"half\s*dime", t):
        return "half_dime"
    if re.search(r"two[\s-]*cents?|\b2\s*c(?:ents?)?\b", t):
        return "two_cent"
    if re.search(r"three[\s-]*cents?|\b3\s*c(?:ents?)?\b", t):
        return "three_cent"
    if re.search(r"quarter|\b25\s*c(?:ents?)?\b", t):
        return "quarter"
    if re.search(r"\bdime\b|\b10\s*c(?:ents?)?\b", t):
        return "dime"
    if re.search(r"nickel|\b5\s*c(?:ents?)?\b", t):
        return "nickel"
    if re.search(r"\bcent\b|penny|\b1\s*c(?:ents?)?\b", t):
        return "cent"
    if re.search(r"dollar|\$\s*1\b|\b1\s*usd", t):
        return "dollar"
    return ""


def _item_text(item: CollectionItem) -> str:
    attrs = item.attributes if isinstance(item.attributes, dict) else {}
    parts = [
        item.title,
        item.series,
        item.variety,
        item.designer,
        item.denomination,
        item.country,
        " ".join(str(v) for v in (item.tags or []) if isinstance(v, str)),
        " ".join(str(v) for v in attrs.values() if isinstance(v, str)),
    ]
    return " ".join(p for p in parts if p).lower()


def _card_number_key(raw: Any) -> str:
    s = str(raw or "").strip()
    if not s:
        return ""
    s = s.split("/")[0].strip().lstrip("#").lstrip("0")
    return s.lower() or "0"


def _attr(item: CollectionItem, key: str) -> str:
    attrs = item.attributes if isinstance(item.attributes, dict) else {}
    return str(attrs.get(key) or "").strip()


# ---------------------------------------------------------------------------
# Slot matching
# ---------------------------------------------------------------------------


def slot_matches(criteria: dict[str, Any], item: CollectionItem) -> int | None:
    """Return a specificity score (number of satisfied criteria) or ``None`` when the item does not fit."""
    if not criteria:
        return None
    family = item_family(item)
    if family == "OTHER":
        return None
    wanted_family = criteria.get("category")
    if wanted_family and str(wanted_family).upper() != family:
        return None
    hits = 1 if wanted_family else 0
    text = _item_text(item)

    if "year" in criteria or "year_min" in criteria or "year_max" in criteria:
        year = extract_year(item.year) or extract_year(item.title)
        if year is None:
            return None
        if "year" in criteria and int(criteria["year"]) != year:
            return None
        if "year_min" in criteria and year < int(criteria["year_min"]):
            return None
        if "year_max" in criteria and year > int(criteria["year_max"]):
            return None
        hits += 1

    if "mint_mark" in criteria:
        want = str(criteria["mint_mark"]).strip().upper() or "P"
        if normalize_mint(item.mint_mark, item.title) != want:
            return None
        hits += 1

    if "denomination" in criteria:
        key = denomination_key(item.denomination, family) or denomination_key(item.title, family)
        if key != str(criteria["denomination"]):
            return None
        hits += 1

    number_matched = False
    if family == "CARD" and ("card_set" in criteria or "card_number" in criteria):
        if "card_set" in criteria:
            have_set = (_attr(item, "card_set") or _attr(item, "set") or text).lower()
            if str(criteria["card_set"]).lower() not in have_set:
                return None
            hits += 1
        if "card_number" in criteria:
            have_num = _card_number_key(_attr(item, "card_number"))
            if have_num:
                if have_num != _card_number_key(criteria["card_number"]):
                    return None
                number_matched = True
                hits += 1
            elif not criteria.get("keywords_any"):
                return None  # no printed number on the item: fall back to name keywords below

    excludes = [str(k).lower() for k in (criteria.get("exclude_keywords") or [])]
    if excludes and any(k in text for k in excludes):
        return None

    keywords = [str(k).lower() for k in (criteria.get("keywords_any") or [])]
    if keywords and not number_matched:
        if not any(k in text for k in keywords):
            return None
        hits += 1

    return hits or None


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------


@dataclass
class GradeScore:
    grade_points: float = 0.0
    bonus: float = 0.0
    is_raw: bool = True
    has_grade: bool = False
    label: str = ""
    badges: list[str] = field(default_factory=list)


def parse_grade_points(grade_text: str, family: str) -> float | None:
    """Normalise a grade string to the unified 1-70 scale (cards x7); ``None`` when unknown."""
    text = (grade_text or "").strip().upper()
    if not text:
        return None
    for m in _NUM_RE.finditer(text):
        val = float(m.group(1))
        if 1 <= val <= 70:
            if family == "CARD" and val <= 10:
                val *= CARD_GRADE_SCALE
            return round(val, 2)
    for word, pts in _WORD_GRADES:
        if re.search(rf"\b{re.escape(word)}\b", text):
            return float(pts)
    return None


def score_inputs(
    *,
    grade: str,
    grading_service: str,
    family: str,
    extra_text: str = "",
    estimated_grade: str = "",
    cac: bool | None = None,
    epq: bool | None = None,
) -> GradeScore:
    service = (grading_service or "").strip().upper()
    is_raw = service in _RAW_SERVICES
    points = parse_grade_points(grade, family)
    if points is None and is_raw:
        points = parse_grade_points(estimated_grade, family)
    result = GradeScore(is_raw=is_raw, has_grade=points is not None, grade_points=points or 0.0)
    if is_raw:
        result.label = RAW_LABEL
        result.badges = ["RAW"]
        return result
    haystack = f"{grade} {extra_text}"
    has_cac = bool(_CAC_RE.search(haystack)) if cac is None else cac
    has_epq = bool(_EPQ_RE.search(haystack)) if epq is None else epq
    if has_cac:
        result.bonus += CAC_BONUS
        result.badges.append("CAC")
    if has_epq:
        result.bonus += EPQ_BONUS
        result.badges.append("EPQ")
    result.label = service
    return result


def score_item(item: CollectionItem) -> GradeScore:
    attrs = item.attributes if isinstance(item.attributes, dict) else {}
    extra = " ".join(
        [item.variety or "", " ".join(str(t) for t in (item.tags or []) if isinstance(t, str))]
        + [str(v) for v in attrs.values() if isinstance(v, str)]
    )
    return score_inputs(
        grade=item.grade,
        grading_service=item.grading_service,
        family=item_family(item),
        extra_text=extra,
        estimated_grade=item.estimated_grade,
    )


def slot_score(score: GradeScore, weight: float) -> float:
    return round(score.grade_points * weight + score.bonus, 2)


# ---------------------------------------------------------------------------
# Album evaluation
# ---------------------------------------------------------------------------


def _album_family(album: UserAlbumSet) -> str | None:
    return album.template.category if album.template_id else None


def eligible_items(album: UserAlbumSet):
    return CollectionItem.objects.filter(workspace=album.workspace, status__in=MATCHABLE_STATUSES)


def candidates_for_slot(album: UserAlbumSet, position: int) -> list[tuple[CollectionItem, int]]:
    """Items that fit a slot's criteria, best (specificity, grade) first."""
    slot = next((s for s in album.slot_definitions() if s["position"] == position), None)
    if slot is None:
        return []
    criteria = _with_album_family(slot["match_criteria"], album)
    out: list[tuple[CollectionItem, int]] = []
    for item in eligible_items(album).select_related("container"):
        spec = slot_matches(criteria, item)
        if spec is not None:
            out.append((item, spec))
    out.sort(key=lambda pair: (pair[1], score_item(pair[0]).grade_points), reverse=True)
    return out


def _with_album_family(criteria: dict[str, Any], album: UserAlbumSet) -> dict[str, Any]:
    fam = _album_family(album)
    if fam and "category" not in criteria:
        return {**criteria, "category": fam}
    return criteria


@transaction.atomic
def auto_match_album(album: UserAlbumSet) -> dict[str, int]:
    """(Re)compute automatic slot assignments while preserving every manual assignment/clear."""
    slots = album.slot_definitions()
    existing = {a.position: a for a in album.assignments.all()}
    manual_positions = {pos for pos, a in existing.items() if a.manual_override}
    used_items = {
        a.item_id for a in existing.values() if a.manual_override and a.item_id is not None
    }

    items = list(eligible_items(album))
    scores = {i.id: score_item(i).grade_points for i in items}
    pairs: list[tuple[int, float, int, str, Any]] = []
    for slot in slots:
        if slot["position"] in manual_positions:
            continue
        criteria = _with_album_family(slot["match_criteria"], album)
        for item in items:
            if item.id in used_items:
                continue
            spec = slot_matches(criteria, item)
            if spec is not None:
                pairs.append((spec, scores[item.id], -slot["position"], slot["position"], item))
    pairs.sort(key=lambda p: (p[0], p[1], p[2]), reverse=True)

    chosen: dict[int, Any] = {}
    taken: set[Any] = set(used_items)
    for _spec, _grade, _neg, position, item in pairs:
        if position in chosen or item.id in taken:
            continue
        chosen[position] = item
        taken.add(item.id)

    slot_by_pos = {s["position"]: s for s in slots}
    stats = {"matched": 0, "cleared": 0, "kept_manual": len(manual_positions)}
    for position, item in chosen.items():
        slot_id = slot_by_pos[position]["slot_id"]
        AlbumSlotAssignment.objects.update_or_create(
            album_set=album,
            position=position,
            defaults={"slot_id": slot_id, "item": item, "manual_override": False},
        )
        stats["matched"] += 1
    for position, assignment in existing.items():
        if assignment.manual_override or position in chosen:
            continue
        assignment.delete()
        stats["cleared"] += 1
    owned_positions = {a.position for a in album.assignments.filter(item__isnull=False)}
    if owned_positions:
        WantListItem.objects.filter(
            source_album=album, source_position__in=owned_positions, is_fulfilled=False
        ).update(is_fulfilled=True)
    return stats


def _thumb_url(item: CollectionItem) -> str | None:
    from apps.catalog.api import _signed_field_url

    photos = list(item.photos.all())
    if not photos:
        return None
    primary = next((p for p in photos if p.is_primary), photos[0])
    return _signed_field_url(primary.thumbnail) or _signed_field_url(primary.image)


def _rows(album: UserAlbumSet, *, with_thumbs: bool = True) -> list[dict[str, Any]]:
    slots = album.slot_definitions()
    assignments = {
        a.position: a
        for a in album.assignments.select_related("item").prefetch_related("item__photos")
    }
    rows: list[dict[str, Any]] = []
    for slot in slots:
        assignment = assignments.get(slot["position"])
        item = assignment.item if assignment else None
        row: dict[str, Any] = {
            "position": slot["position"],
            "label": slot["label"],
            "weight": slot["weight"],
            "is_key_date": slot["is_key_date"],
            "slot_tier": slot.get("slot_tier") or ("KEY_DATE" if slot["is_key_date"] else "COMMON"),
            "status": "OWNED" if item else "MISSING",
            "manual_override": bool(assignment and assignment.manual_override),
            "item": None,
            "grade_points": 0.0,
            "bonus": 0.0,
            "slot_score": 0.0,
            "score_label": "",
            "has_grade": False,
            "market_value": None,
        }
        if item is not None:
            sc = score_item(item)
            row.update(
                grade_points=sc.grade_points,
                bonus=sc.bonus,
                slot_score=slot_score(sc, slot["weight"]),
                score_label=sc.label,
                has_grade=sc.has_grade,
                market_value=str(item.market_value_unit) if item.market_value_unit is not None else None,
                item={
                    "id": item.id,
                    "title": item.title,
                    "year": item.year,
                    "mint_mark": item.mint_mark,
                    "grading_service": item.grading_service or "NONE",
                    "grade": item.grade,
                    "is_slab": not sc.is_raw,
                    "is_raw": sc.is_raw,
                    "badges": sc.badges,
                    "thumbnail_url": _thumb_url(item) if with_thumbs else None,
                },
            )
        rows.append(row)
    return rows


def summarize_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(rows)
    owned = [r for r in rows if r["status"] == "OWNED"]
    graded = [r for r in owned if r["has_grade"]]
    weight_sum = sum(r["weight"] for r in graded)
    avg = (
        round(sum(r["grade_points"] * r["weight"] for r in graded) / weight_sum, 2)
        if weight_sum
        else 0.0
    )
    by_service: dict[str, int] = {}
    for r in owned:
        svc = r["item"]["grading_service"] or "NONE"
        by_service[svc] = by_service.get(svc, 0) + 1
    return {
        "total_slots": total,
        "owned_slots": len(owned),
        "missing_slots": total - len(owned),
        "completion_pct": round(len(owned) / total * 100, 2) if total else 0.0,
        "average_grade": avg,
        "total_score": round(sum(r["slot_score"] for r in owned), 2),
        "grading_services": by_service,
    }


def evaluate_album(album: UserAlbumSet, *, with_thumbs: bool = True) -> dict[str, Any]:
    rows = _rows(album, with_thumbs=with_thumbs)
    return {"summary": summarize_rows(rows), "slots": rows}


# ---------------------------------------------------------------------------
# "What If?" simulator (never persists anything)
# ---------------------------------------------------------------------------


def _pick_slot_for_candidate(album: UserAlbumSet, candidate: dict[str, Any]) -> int | None:
    family = _album_family(album) or candidate.get("category") or "COIN"
    best: tuple[int, int] | None = None
    year = extract_year(candidate.get("year"))
    mint = normalize_mint(candidate.get("mint_mark", ""), candidate.get("title", ""))
    denom = denomination_key(str(candidate.get("denomination") or ""), family) or denomination_key(
        str(candidate.get("title") or ""), family
    )
    text = " ".join(str(candidate.get(k) or "") for k in ("title", "series", "variety")).lower()
    for slot in album.slot_definitions():
        c = slot["match_criteria"]
        if not c:
            continue
        pts = 0
        if "year" in c:
            if year != int(c["year"]):
                continue
            pts += 2
        if "year_min" in c or "year_max" in c:
            if year is None or year < int(c.get("year_min", 0)) or year > int(c.get("year_max", 9999)):
                continue
            pts += 1
        if "mint_mark" in c:
            if mint != (str(c["mint_mark"]).upper() or "P"):
                continue
            pts += 2
        if "denomination" in c:
            if denom != c["denomination"]:
                continue
            pts += 1
        if "card_number" in c:
            if _card_number_key(candidate.get("card_number")) != _card_number_key(c["card_number"]):
                continue
            pts += 3
        kws = [str(k).lower() for k in (c.get("keywords_any") or [])]
        if kws and any(k in text for k in kws):
            pts += 1
        if pts and (best is None or pts > best[0]):
            best = (pts, slot["position"])
    return best[1] if best else None


def simulate_what_if(album: UserAlbumSet, candidate: dict[str, Any]) -> dict[str, Any]:
    """Project score/completion/avg grade/cost for adding or upgrading a slot with ``candidate``."""
    rows = _rows(album, with_thumbs=False)
    current = summarize_rows(rows)

    position = candidate.get("slot_position")
    if position is None:
        position = _pick_slot_for_candidate(album, candidate)
    row = next((r for r in rows if r["position"] == position), None) if position is not None else None
    if row is None:
        raise ValueError("Could not match the candidate to a slot in this album; choose a slot_position.")

    family = _album_family(album) or "COIN"
    cand_score = score_inputs(
        grade=str(candidate.get("grade") or ""),
        grading_service=str(candidate.get("grading_service") or "NONE"),
        family=family,
        extra_text="",
        cac=bool(candidate.get("cac")),
        epq=bool(candidate.get("epq")),
    )
    cand_slot_score = slot_score(cand_score, row["weight"])
    was_owned = row["status"] == "OWNED"
    improves = (not was_owned) or cand_slot_score > row["slot_score"]

    projected_rows = [dict(r) for r in rows]
    prow = next(r for r in projected_rows if r["position"] == position)
    if improves:
        prow.update(
            status="OWNED",
            grade_points=cand_score.grade_points,
            bonus=cand_score.bonus,
            slot_score=cand_slot_score,
            score_label=cand_score.label,
            has_grade=cand_score.has_grade,
            item={
                "id": None,
                "title": str(candidate.get("title") or row["label"]),
                "grading_service": (candidate.get("grading_service") or "NONE"),
                "grade": str(candidate.get("grade") or ""),
                "is_raw": cand_score.is_raw,
                "badges": cand_score.badges,
            },
        )
    projected = summarize_rows(projected_rows)

    cost = Decimal(str(candidate.get("cost") or 0)).quantize(Decimal("0.01"))
    credit = Decimal("0.00")
    if improves and was_owned and candidate.get("sell_replaced", True) and row["market_value"]:
        credit = Decimal(str(row["market_value"])).quantize(Decimal("0.01"))
    net_cost = (cost - credit).quantize(Decimal("0.01"))
    previous_points = row["grade_points"] if was_owned else 0.0

    return {
        "slot_position": position,
        "slot_label": row["label"],
        "replaces_item_id": row["item"]["id"] if (was_owned and improves) else None,
        "is_upgrade": was_owned and improves,
        "is_new_slot": not was_owned,
        "improves_set": improves,
        "current": current,
        "projected": projected,
        "score_delta": round(projected["total_score"] - current["total_score"], 2),
        "completion_delta": round(projected["completion_pct"] - current["completion_pct"], 2),
        "average_grade_delta": round(projected["average_grade"] - current["average_grade"], 2),
        "grade_gain": round(cand_score.grade_points - previous_points, 2) if improves else 0.0,
        "candidate_score_label": cand_score.label,
        "cost": str(cost),
        "credit": str(credit),
        "net_cost_delta": str(net_cost),
        "persisted": False,
    }


def suggest_templates_for_workspace(workspace: Any, *, limit: int = 6) -> list[dict[str, Any]]:
    """
    Evaluate active vault items against unstarted official RegistryTemplates and
    return top matching album suggestions sorted by matched slot count.
    """
    from apps.registry.models import RegistryTemplate, UserAlbumSet

    items = list(
        CollectionItem.objects.filter(
            workspace=workspace,
            is_sample=False,
            quantity__gt=0,
        ).exclude(status__in=["SOLD", "DISPOSED"])
    )
    if not items:
        return []

    by_family: dict[str, list[CollectionItem]] = {}
    for item in items:
        fam = item_family(item)
        if fam != "OTHER":
            by_family.setdefault(fam, []).append(item)

    started_template_ids = set(
        UserAlbumSet.objects.filter(workspace=workspace, template__isnull=False).values_list(
            "template_id", flat=True
        )
    )
    templates = (
        RegistryTemplate.objects.exclude(id__in=started_template_ids)
        .prefetch_related("slots")
    )

    suggestions: list[dict[str, Any]] = []
    for tpl in templates:
        slots = list(tpl.slots.all())
        slot_count = len(slots)
        if slot_count == 0:
            continue
        pool = by_family.get(tpl.category, items)
        if not pool:
            continue

        used_item_ids: set[Any] = set()
        matched_titles: list[str] = []
        matched_count = 0
        for slot in slots:
            crit = dict(slot.match_criteria_json or {})
            if tpl.category and "category" not in crit:
                crit["category"] = tpl.category
            best_item: CollectionItem | None = None
            best_spec = 0
            for item in pool:
                if item.id in used_item_ids:
                    continue
                spec = slot_matches(crit, item)
                if spec is not None and spec > best_spec:
                    best_spec = spec
                    best_item = item
            if best_item is not None:
                used_item_ids.add(best_item.id)
                matched_count += 1
                if len(matched_titles) < 3:
                    matched_titles.append(best_item.title)

        min_required = 1 if slot_count <= 5 else 2
        if matched_count < min_required:
            continue
        completion_pct = round((matched_count / slot_count) * 100.0, 1)
        suggestions.append(
            {
                "template_id": str(tpl.id),
                "slug": tpl.slug,
                "name": tpl.name,
                "category": tpl.category,
                "subcategory": tpl.subcategory,
                "description": tpl.description,
                "matched_count": matched_count,
                "slot_count": slot_count,
                "completion_pct": completion_pct,
                "sample_titles": matched_titles,
            }
        )

    suggestions.sort(
        key=lambda s: (-s["matched_count"], -s["completion_pct"], s["name"].lower())
    )
    return suggestions[:limit]
