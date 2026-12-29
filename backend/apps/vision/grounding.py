"""Corpus-grounded identification: candidate retrieval, observation schema, and prompt audit."""

from __future__ import annotations

import difflib
import re
from typing import Any

from django.conf import settings

from apps.catalog.reference_models import (
    CorpusEstimate,
    CorpusIssue,
    CorpusSpec,
    StaticBanknoteSpec,
    StaticCardSpec,
    StaticNumismaticSpec,
)

# Visible-only fields that AI is permitted to return during identification.
# Non-visible catalog facts (mintage, diameter_mm, thickness_mm, edge_type,
# designer, composition) are deliberately excluded.
OBSERVATION_SCHEMA_KEYS: frozenset[str] = frozenset(
    {
        "category",
        "title",
        "inscribed_text",
        "observed_text",
        "country",
        "year",
        "mint_mark",
        "mint_or_refiner",
        "denomination",
        "series",
        "design_features",
        "stamped_weight_value",
        "stamped_weight_unit",
        "stamped_purity",
        "weight_value",
        "weight_unit",
        "purity",
        "metal_type",
        "grading_service",
        "cert_number",
        "grade",
        "slab_designation",
        "serial_number",
        "holder_text",
        "label_catalog_number",
        "variety",
        "error_type",
        "estimated_grade",
        "raw_condition",
        "card_game",
        "set_name",
        "set_code",
        "card_number",
        "rarity",
        "card_finish",
        "card_edition",
        "language",
        "ai_confidence",
        "notes",
        "authenticity",
        "selected_issue_id",
        "shortlist_issue_ids",
    }
)

# Catalog-fact fields that MUST come from the corpus or authoritative providers,
# never from AI inference (unless explicitly printed on the item or label).
CATALOG_ONLY_FIELDS: frozenset[str] = frozenset(
    {
        "mintage",
        "composition",
        "diameter_mm",
        "thickness_mm",
        "edge_type",
        "designer",
        "gross_weight_grams",
        "fine_troy_oz",
    }
)

_FORBIDDEN_PROMPT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "goldback_weight_table",
        re.compile(r"1/4\s*=\s*0\.00025\s*ozt.*1/2\s*=\s*0\.0005", re.IGNORECASE | re.DOTALL),
    ),
    (
        "micro_gold_density_table",
        re.compile(r"1/2000\s*ozt\s*=\s*0\.0005.*1/1000\s*ozt\s*=\s*0\.001", re.IGNORECASE | re.DOTALL),
    ),
    (
        "semiquincentennial_2026_spec_table",
        re.compile(r"Emerging Liberty dime.*2\.268", re.IGNORECASE | re.DOTALL),
    ),
    (
        "privy_year_list",
        re.compile(r"2020 V75 WWII privy.*2024 Star privy", re.IGNORECASE | re.DOTALL),
    ),
    (
        "goldback_formula_shortcut",
        re.compile(r"at denomination/1000", re.IGNORECASE),
    ),
)


def is_corpus_grounded_enabled() -> bool:
    """Feature switch for rolling out corpus-grounded identification."""
    return bool(getattr(settings, "CORPUS_GROUNDED_IDENTIFY_ENABLED", False))


def get_candidate_limit() -> int:
    raw = getattr(settings, "CORPUS_CANDIDATE_LIMIT", 8)
    try:
        return max(1, min(20, int(raw)))
    except (TypeError, ValueError):
        return 8


def audit_prompt_for_embedded_catalogs(prompt_text: str) -> list[str]:
    """Return rule names for any embedded static catalog tables found in a prompt."""
    text = prompt_text or ""
    hits: list[str] = []
    for name, pattern in _FORBIDDEN_PROMPT_PATTERNS:
        if pattern.search(text):
            hits.append(name)
    return hits


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(t) >= 2}


def _extract_year(raw: Any) -> int | None:
    if raw is None:
        return None
    m = re.search(r"\b(1[5-9]\d{2}|20\d{2})\b", str(raw))
    return int(m.group(1)) if m else None


def _year_matches(observed_year: int | None, year_start: int | None, year_end: int | None) -> bool | None:
    if observed_year is None or (year_start is None and year_end is None):
        return None
    if year_start is not None and observed_year < year_start:
        return False
    if year_end is not None and observed_year > year_end:
        return False
    return True


def _score_candidate(
    *,
    query_text: str,
    query_tokens: set[str],
    observed_year: int | None,
    observed_denom: str,
    observed_issuer: str,
    category: str,
    cand_title: str,
    cand_category: str,
    cand_denom: str,
    cand_issuer: str,
    cand_year_start: int | None,
    cand_year_end: int | None,
    visual_score: float = 0.0,
) -> tuple[float, list[str]]:
    score = 0.0
    reasons: list[str] = []
    title_l = cand_title.lower()
    cand_toks = _tokens(f"{cand_title} {cand_denom} {cand_issuer}")

    if query_tokens and cand_toks:
        overlap = len(query_tokens & cand_toks) / max(1, len(query_tokens | cand_toks))
        score += overlap * 0.55
        if overlap > 0:
            reasons.append("token_overlap")

    if query_text and title_l:
        seq = difflib.SequenceMatcher(None, query_text.lower()[:120], title_l[:120]).ratio()
        score += seq * 0.30
        if seq >= 0.45:
            reasons.append("fuzzy_match")

    if observed_denom and cand_denom and observed_denom.lower() in cand_denom.lower():
        score += 0.12
        reasons.append("denomination_match")

    if observed_issuer and cand_issuer and observed_issuer.lower() in cand_issuer.lower():
        score += 0.10
        reasons.append("issuer_match")

    if category and cand_category and category.upper() == cand_category.upper():
        score += 0.06

    yr_ok = _year_matches(observed_year, cand_year_start, cand_year_end)
    if yr_ok is True:
        score += 0.18
        reasons.append("year_match")
    elif yr_ok is False:
        score -= 0.45
        reasons.append("year_conflict")

    if visual_score > 0:
        score += min(0.5, float(visual_score) * 0.4)
        reasons.append("visual_similarity")

    return round(score, 4), reasons


def retrieve_corpus_candidates(
    *,
    ocr_text: str = "",
    hints: dict[str, Any] | None = None,
    category: str = "",
    visual_scores: dict[str, float] | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """Return a bounded, ranked list of corpus candidates for observation grounding."""
    bound = get_candidate_limit() if limit is None else max(1, min(20, int(limit)))
    hints_map = hints if isinstance(hints, dict) else {}
    query_parts = [
        str(ocr_text or ""),
        str(hints_map.get("title") or ""),
        str(hints_map.get("series") or ""),
        str(hints_map.get("denomination") or ""),
        str(hints_map.get("country") or ""),
        str(hints_map.get("mint_or_refiner") or ""),
        str(hints_map.get("year") or ""),
    ]
    query_text = " ".join(p.strip() for p in query_parts if p and p.strip())
    q_tokens = _tokens(query_text)
    if not query_text and not visual_scores:
        return []

    observed_year = _extract_year(hints_map.get("year") or ocr_text)
    observed_denom = str(hints_map.get("denomination") or "").strip()
    observed_issuer = str(hints_map.get("country") or hints_map.get("issuer") or "").strip()
    vis_map = visual_scores if isinstance(visual_scores, dict) else {}

    scored: list[dict[str, Any]] = []

    issues = CorpusIssue.objects.select_related("corpus_type", "issuer", "mint").all()[:1000]
    if issues:
        for iss in issues:
            ctype = iss.corpus_type
            issuer_name = iss.issuer.name if iss.issuer else ""
            title = str(iss.title or (ctype.name if ctype else iss.issue_id)).strip()
            cat = str(iss.asset_class or (ctype.asset_class if ctype else "") or "COIN").upper()
            denom = str(iss.denomination or (ctype.denomination if ctype else ""))
            y_start = iss.year if iss.year is not None else (iss.year_start if iss.year_start is not None else (ctype.year_start if ctype else None))
            y_end = iss.year if iss.year is not None else (iss.year_end if iss.year_end is not None else (ctype.year_end if ctype else None))
            vis = float(vis_map.get(iss.issue_id) or vis_map.get(ctype.type_id if ctype else "") or 0.0)
            score, reasons = _score_candidate(
                query_text=query_text,
                query_tokens=q_tokens,
                observed_year=observed_year,
                observed_denom=observed_denom,
                observed_issuer=observed_issuer,
                category=category,
                cand_title=title,
                cand_category=cat,
                cand_denom=denom,
                cand_issuer=issuer_name,
                cand_year_start=y_start,
                cand_year_end=y_end,
                visual_score=vis,
            )
            if score < 0.22 and vis <= 0:
                continue
            scored.append(
                {
                    "issue_id": iss.issue_id,
                    "type_id": ctype.type_id if ctype else "",
                    "title": title,
                    "category": cat,
                    "year_start": y_start,
                    "year_end": y_end,
                    "denomination": denom,
                    "issuer": issuer_name,
                    "distinguishing_features": ", ".join(
                        p
                        for p in (
                            denom,
                            f"{y_start}-{y_end}" if y_start and y_end and y_start != y_end else str(y_start or ""),
                            iss.mint_mark or (iss.mint.mint_mark if iss.mint else ""),
                        )
                        if p
                    ),
                    "score": score,
                    "match_reasons": reasons,
                }
            )
    else:
        # Fallback for unit tests where only StaticNumismaticSpec/Banknote/Card are seeded.
        for s in StaticNumismaticSpec.objects.all()[:500]:
            vis = float(vis_map.get(s.ref_key) or 0.0)
            score, reasons = _score_candidate(
                query_text=query_text,
                query_tokens=q_tokens,
                observed_year=observed_year,
                observed_denom=observed_denom,
                observed_issuer=observed_issuer,
                category=category,
                cand_title=s.title,
                cand_category=s.item_kind or "COIN",
                cand_denom=s.denomination or "",
                cand_issuer=s.country or "",
                cand_year_start=s.year_start,
                cand_year_end=s.year_end,
                visual_score=vis,
            )
            if score < 0.22 and vis <= 0:
                continue
            scored.append(
                {
                    "issue_id": s.ref_key,
                    "type_id": s.series or s.ref_key,
                    "title": s.title,
                    "category": s.item_kind or "COIN",
                    "year_start": s.year_start,
                    "year_end": s.year_end,
                    "denomination": s.denomination or "",
                    "issuer": s.country or "",
                    "distinguishing_features": ", ".join(
                        p
                        for p in (
                            s.denomination or "",
                            f"{s.year_start}-{s.year_end}"
                            if s.year_start and s.year_end and s.year_start != s.year_end
                            else str(s.year_start or ""),
                            ",".join(s.valid_mint_marks or []),
                        )
                        if p
                    ),
                    "score": score,
                    "match_reasons": reasons,
                }
            )
        for b in StaticBanknoteSpec.objects.all()[:200]:
            vis = float(vis_map.get(b.ref_key) or 0.0)
            score, reasons = _score_candidate(
                query_text=query_text,
                query_tokens=q_tokens,
                observed_year=observed_year,
                observed_denom=observed_denom,
                observed_issuer=observed_issuer,
                category=category,
                cand_title=b.title,
                cand_category="PAPER",
                cand_denom=b.denomination or "",
                cand_issuer=b.country or "",
                cand_year_start=None,
                cand_year_end=None,
                visual_score=vis,
            )
            if score >= 0.22 or vis > 0:
                scored.append(
                    {
                        "issue_id": b.ref_key,
                        "type_id": b.series or b.ref_key,
                        "title": b.title,
                        "category": "PAPER",
                        "year_start": None,
                        "year_end": None,
                        "denomination": b.denomination or "",
                        "issuer": b.country or "",
                        "distinguishing_features": b.friedberg_number or b.pick_number or b.denomination or "",
                        "score": score,
                        "match_reasons": reasons,
                    }
                )
        for c in StaticCardSpec.objects.all()[:200]:
            vis = float(vis_map.get(c.ref_key) or 0.0)
            score, reasons = _score_candidate(
                query_text=query_text,
                query_tokens=q_tokens,
                observed_year=observed_year,
                observed_denom=observed_denom,
                observed_issuer=observed_issuer,
                category=category,
                cand_title=f"{c.card_name} {c.set_name} {c.card_number}".strip(),
                cand_category="CARD",
                cand_denom="",
                cand_issuer=c.card_game or "",
                cand_year_start=c.release_year,
                cand_year_end=c.release_year,
                visual_score=vis,
            )
            if score >= 0.22 or vis > 0:
                scored.append(
                    {
                        "issue_id": c.ref_key,
                        "type_id": c.set_code or c.set_name or c.ref_key,
                        "title": f"{c.card_name} ({c.set_name} #{c.card_number})".strip(),
                        "category": "CARD",
                        "year_start": c.release_year,
                        "year_end": c.release_year,
                        "denomination": "",
                        "issuer": c.card_game or "",
                        "distinguishing_features": f"{c.set_code} #{c.card_number}".strip(),
                        "score": score,
                        "match_reasons": reasons,
                    }
                )

    scored.sort(key=lambda r: (-r["score"], r["issue_id"]))
    return scored[:bound]


def format_candidates_context(candidates: list[dict[str, Any]]) -> str:
    """Render candidate list for per-request user prompt content (never static prefix)."""
    if not candidates:
        return ""
    lines = ["Candidate corpus issues (choose one issue_id, shortlist_issue_ids, or leave empty):"]
    for c in candidates:
        feat = c.get("distinguishing_features") or ""
        lines.append(f"- {c['issue_id']} | {c['title']} | {c.get('category', '')} | {feat}".rstrip(" |"))
    return "\n".join(lines) + "\n"


def validate_candidate_selection(
    selection: dict[str, Any],
    *,
    offered_candidates: list[dict[str, Any]],
    observed_year: Any = None,
) -> dict[str, Any]:
    """Validate AI selection against offered candidate IDs and observed year."""
    by_id = {str(c.get("issue_id") or ""): c for c in offered_candidates if c.get("issue_id")}
    raw_sel = str(selection.get("selected_issue_id") or "").strip()
    raw_shortlist = selection.get("shortlist_issue_ids")
    shortlist = [
        str(x).strip()
        for x in (raw_shortlist if isinstance(raw_shortlist, list) else [])
        if str(x).strip() in by_id
    ]
    obs_year = _extract_year(observed_year if observed_year is not None else selection.get("year"))

    if raw_sel:
        if raw_sel not in by_id:
            return {
                "status": "REJECTED_INVENTED",
                "selected_issue_id": "",
                "shortlist_ids": shortlist,
                "reason": "invented_identifier",
            }
        chosen = by_id[raw_sel]
        if _year_matches(obs_year, chosen.get("year_start"), chosen.get("year_end")) is False:
            return {
                "status": "REJECTED_CONTRADICTION",
                "selected_issue_id": "",
                "shortlist_ids": shortlist or [raw_sel],
                "reason": "year_contradiction",
            }
        return {
            "status": "SELECTED",
            "selected_issue_id": raw_sel,
            "shortlist_ids": shortlist or [raw_sel],
            "reason": "valid_selection",
        }

    if shortlist:
        return {
            "status": "SHORTLIST",
            "selected_issue_id": "",
            "shortlist_ids": shortlist,
            "reason": "multiple_candidates",
        }

    return {
        "status": "NOT_IN_CATALOG",
        "selected_issue_id": "",
        "shortlist_ids": [],
        "reason": "no_candidate_selected",
    }


def resolve_from_observations(
    observations: dict[str, Any],
    *,
    limit: int | None = None,
) -> dict[str, Any]:
    """Second-pass deterministic retrieval when initial OCR retrieval was empty."""
    hints = {
        "title": observations.get("title") or "",
        "series": observations.get("series") or "",
        "denomination": observations.get("denomination") or "",
        "country": observations.get("country") or "",
        "mint_or_refiner": observations.get("mint_or_refiner") or "",
        "year": observations.get("year") or "",
    }
    text = " ".join(
        str(observations.get(k) or "")
        for k in ("inscribed_text", "observed_text", "title", "series", "denomination", "holder_text")
    ).strip()
    candidates = retrieve_corpus_candidates(
        ocr_text=text,
        hints=hints,
        category=str(observations.get("category") or ""),
        limit=limit,
    )
    obs_year = _extract_year(observations.get("year"))
    consistent = [
        c
        for c in candidates
        if _year_matches(obs_year, c.get("year_start"), c.get("year_end")) is not False
    ]
    if len(consistent) == 1 and consistent[0]["score"] >= 0.45:
        return {
            "status": "SELECTED",
            "selected_issue_id": consistent[0]["issue_id"],
            "candidates": consistent,
        }
    return {
        "status": "SHORTLIST" if consistent else "NOT_IN_CATALOG",
        "selected_issue_id": "",
        "candidates": consistent,
    }


def apply_corpus_facts_to_candidate(
    candidate: dict[str, Any],
    issue_id: str,
    *,
    offered_candidates: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Strip AI-supplied catalog facts and fill exclusively from corpus records."""
    out = dict(candidate)
    # Never accept AI-supplied catalog-only fields unless explicitly printed on label.
    label_num = str(out.get("label_catalog_number") or "").strip()
    for field in CATALOG_ONLY_FIELDS:
        out.pop(field, None)
    if offered_candidates is not None:
        out["corpus_candidates"] = offered_candidates

    if not issue_id:
        out["canonical_issue_id"] = ""
        out["in_catalog"] = False
        out["not_in_catalog"] = True
        if label_num:
            out["label_catalog_number"] = label_num
        return out

    issue = CorpusIssue.objects.select_related("corpus_type", "issuer", "mint").filter(issue_id=issue_id).first()
    if issue is not None:
        out["canonical_issue_id"] = issue.issue_id
        out["canonical_type_id"] = issue.corpus_type_id or ""
        out["in_catalog"] = True
        out["not_in_catalog"] = False
        if issue.mintage is not None:
            out["mintage"] = issue.mintage
        spec = CorpusSpec.objects.filter(spec_id=issue.spec_id).first() if issue.spec_id else None
        if spec is not None:
            if spec.composition:
                out["composition"] = spec.composition
            if spec.diameter_mm is not None:
                out["diameter_mm"] = float(spec.diameter_mm)
            if spec.thickness_mm is not None:
                out["thickness_mm"] = float(spec.thickness_mm)
            if spec.edge_type:
                out["edge_type"] = spec.edge_type
            if spec.weight_g is not None:
                out["gross_weight_grams"] = float(spec.weight_g)
        estimates = list(
            CorpusEstimate.objects.filter(issue_id=issue.issue_id).values(
                "estimate_kind", "value", "estimator", "source_id", "basis"
            )
        )
        if estimates:
            out["estimates"] = estimates
        return out

    static_num = StaticNumismaticSpec.objects.filter(ref_key=issue_id).first()
    if static_num is not None:
        out["canonical_issue_id"] = static_num.ref_key
        out["in_catalog"] = True
        out["not_in_catalog"] = False
        if static_num.mintage is not None:
            out["mintage"] = static_num.mintage
        if static_num.composition:
            out["composition"] = static_num.composition
        if static_num.diameter_mm is not None:
            out["diameter_mm"] = float(static_num.diameter_mm)
        if static_num.thickness_mm is not None:
            out["thickness_mm"] = float(static_num.thickness_mm)
        if static_num.edge_type:
            out["edge_type"] = static_num.edge_type
        if static_num.gross_weight_grams is not None:
            out["gross_weight_grams"] = float(static_num.gross_weight_grams)
        if static_num.fine_troy_oz is not None:
            out["fine_troy_oz"] = float(static_num.fine_troy_oz)
        return out

    out["canonical_issue_id"] = ""
    out["in_catalog"] = False
    out["not_in_catalog"] = True
    return out
