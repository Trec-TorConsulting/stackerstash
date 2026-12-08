"""Persist available factual reference/enrichment onto CollectionItem (one-stop shop)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from apps.catalog.models import CollectionItem

# Fields merged with specs_provenance tracking
SPEC_SCALAR_FIELDS = (
    "mint_mark",
    "mintage",
    "variety",
    "composition",
    "gross_weight_grams",
    "diameter_mm",
    "thickness_mm",
    "edge_type",
    "designer",
    "vam_number",
    "fs_number",
    "breen_number",
    "overton_number",
    "snow_number",
    "error_type",
    "pick_number",
    "friedberg_number",
)

CARD_ATTR_FIELDS = (
    "card_game",
    "set_name",
    "set_code",
    "card_number",
    "rarity",
    "card_finish",
    "card_edition",
    "language",
    "raw_condition",
)


def _empty(val: Any, *, field: str | None = None, provenance: dict[str, str] | None = None) -> bool:
    if field == "is_key_date":
        # Default False with no provenance counts as unset so STATIC can flip it True.
        if provenance is not None and field not in provenance:
            return True
        return val is None
    return val in (None, "", {}, [])


def _set_if_allowed(item: CollectionItem, field: str, value: Any, source: str, provenance: dict[str, str]) -> bool:
    if field == "is_key_date":
        if value is None:
            return False
    elif _empty(value):
        return False
    if provenance.get(field) == "USER":
        return False
    current = getattr(item, field, None)
    if (
        not _empty(current, field=field, provenance=provenance)
        and provenance.get(field) not in (None, "AI", source)
    ):
        # Keep higher-priority non-USER sources unless AI / same source
        if provenance.get(field) in {"STATIC", "PCGS", "NUMISTA", "TRANSITION"} and source == "AI":
            return False
    model_field = CollectionItem._meta.get_field(field)
    max_len = getattr(model_field, "max_length", None)
    if max_len and isinstance(value, str):
        value = value.strip()[:max_len]
    elif model_field.get_internal_type() == "DecimalField" and not isinstance(value, Decimal):
        value = Decimal(str(value))
    elif model_field.get_internal_type() == "BooleanField":
        value = bool(value)
    elif model_field.get_internal_type() in {"PositiveBigIntegerField", "PositiveIntegerField", "IntegerField"}:
        value = int(value)
    setattr(item, field, value)
    provenance[field] = source
    return True


def hydrate_item_from_sources(
    item: CollectionItem,
    sources: list[tuple[str, dict[str, Any]]],
    *,
    save: bool = False,
) -> dict[str, Any]:
    """Merge ordered sources into empty/non-USER item fields.

    Source priority is caller-defined (typically STATIC → PCGS → NUMISTA → AI).
    Ambiguous variety candidates are stored on attributes without inventing a single attribution.
    """
    provenance = dict(item.specs_provenance or {})
    attrs = dict(item.attributes or {})
    updated_fields: list[str] = []

    for source_tag, payload in sources:
        if not payload:
            continue
        specs = dict(payload.get("specs") or payload)

        # Catalog numbers merge
        cats = specs.get("catalog_numbers")
        if isinstance(cats, dict) and cats:
            if provenance.get("catalog_numbers") != "USER":
                merged = dict(item.catalog_numbers or {})
                merged.update({str(k): str(v) for k, v in cats.items() if v not in (None, "")})
                if merged != (item.catalog_numbers or {}):
                    item.catalog_numbers = merged
                    provenance["catalog_numbers"] = source_tag
                    updated_fields.append("catalog_numbers")

        # Key date — only apply True from enrichment (False is the unset default)
        if specs.get("is_key_date") is True:
            if _set_if_allowed(item, "is_key_date", True, source_tag, provenance):
                updated_fields.append("is_key_date")

        # Transition metal composition
        trans = specs.get("transition_metal")
        if isinstance(trans, dict) and trans.get("composition"):
            if _set_if_allowed(item, "composition", trans.get("composition"), "TRANSITION", provenance):
                updated_fields.append("composition")

        # Scalar specs
        for field in SPEC_SCALAR_FIELDS:
            if field in specs and _set_if_allowed(item, field, specs.get(field), source_tag, provenance):
                updated_fields.append(field)

        # Fancy serial tags (append unique)
        tags = specs.get("fancy_serial_tags") or specs.get("serial_patterns")
        serial_analysis = specs.get("serial_analysis")
        if isinstance(serial_analysis, dict):
            patterns = serial_analysis.get("patterns") or []
            if patterns:
                tags = list(tags or []) + list(patterns)
            if serial_analysis.get("is_star_note") and "STAR" not in [str(t).upper() for t in (tags or [])]:
                tags = list(tags or []) + ["STAR"]
        if tags and provenance.get("fancy_serial_tags") != "USER":
            existing = list(item.fancy_serial_tags or [])
            for tag in tags:
                t = str(tag).strip()
                if t and t not in existing:
                    existing.append(t)
            if existing != list(item.fancy_serial_tags or []):
                item.fancy_serial_tags = existing
                provenance["fancy_serial_tags"] = source_tag
                updated_fields.append("fancy_serial_tags")

        # Variety candidates (never auto-pick when multiple)
        candidates = specs.get("variety_candidates") or specs.get("varieties") or []
        if isinstance(candidates, list) and candidates:
            attrs["variety_candidates"] = candidates
            # Unambiguous single famous error may fill attribution fields
            if len(candidates) == 1 and isinstance(candidates[0], dict):
                only = candidates[0]
                cats = only.get("catalog_numbers") or {}
                if isinstance(cats, dict):
                    if cats.get("FS") and _set_if_allowed(item, "fs_number", cats.get("FS"), source_tag, provenance):
                        updated_fields.append("fs_number")
                    if cats.get("VAM") and _set_if_allowed(item, "vam_number", cats.get("VAM"), source_tag, provenance):
                        updated_fields.append("vam_number")
                err = only.get("error_type") or ""
                if err and _set_if_allowed(item, "error_type", err, source_tag, provenance):
                    updated_fields.append("error_type")
                title = only.get("title") or ""
                if title and _set_if_allowed(item, "variety", title[:120], source_tag, provenance):
                    updated_fields.append("variety")

        # Card attributes
        for field in CARD_ATTR_FIELDS:
            val = specs.get(field) or payload.get(field)
            if _empty(val):
                continue
            if provenance.get(field) == "USER":
                continue
            current = attrs.get(field) or getattr(item, field, None) if hasattr(item, field) else attrs.get(field)
            # card fields live in attributes; series may mirror set_name
            if field in attrs and not _empty(attrs.get(field)) and provenance.get(field) not in (None, "AI", source_tag):
                continue
            if _empty(attrs.get(field)):
                attrs[field] = val
                provenance[field] = source_tag
                updated_fields.append(field)
                if field == "set_name" and _empty(item.series):
                    item.series = str(val)[:120]

        # External card ids into catalog_numbers
        ext = specs.get("external_ids")
        if isinstance(ext, dict) and ext and provenance.get("catalog_numbers") != "USER":
            merged = dict(item.catalog_numbers or {})
            merged.update({str(k): str(v) for k, v in ext.items() if v not in (None, "")})
            item.catalog_numbers = merged
            provenance["catalog_numbers"] = source_tag
            updated_fields.append("catalog_numbers")

    item.specs_provenance = provenance
    item.attributes = attrs
    result = {"updated_fields": sorted(set(updated_fields)), "provenance": provenance}
    if save:
        item.save()
    return result


def hydrate_from_static_match(item: CollectionItem, match: dict[str, Any] | None, *, save: bool = False) -> dict[str, Any]:
    if not match or not match.get("matched"):
        return {"updated_fields": [], "provenance": dict(item.specs_provenance or {})}
    candidate = dict(match.get("candidate") or {})
    specs = dict(match.get("specs") or {})
    # Lift candidate identity/spec fields into specs blob
    for key in (
        "mintage",
        "mint_mark",
        "composition",
        "diameter_mm",
        "thickness_mm",
        "is_key_date",
        "variety_candidates",
        "friedberg_number",
        "pick_number",
        "card_game",
        "set_name",
        "set_code",
        "card_number",
        "rarity",
    ):
        if key in candidate and key not in specs:
            specs[key] = candidate[key]
    if match.get("key") and "catalog_numbers" not in specs:
        specs.setdefault("catalog_numbers", {})
        if isinstance(specs["catalog_numbers"], dict):
            specs["catalog_numbers"]["static_ref_key"] = match["key"]
    # Friedberg from banknote specs
    if specs.get("catalog_number") and not specs.get("friedberg_number"):
        cat = str(specs.get("catalog_number") or "")
        if cat.upper().startswith("FR"):
            specs["friedberg_number"] = cat
    return hydrate_item_from_sources(item, [("STATIC", specs)], save=save)


def build_query_for_item(item: CollectionItem) -> str:
    parts = [
        str(item.year or ""),
        str(item.mint_mark or ""),
        str(item.series or ""),
        str(item.title or ""),
        str(item.denomination or ""),
        str(item.friedberg_number or ""),
        str(item.pick_number or ""),
    ]
    return " ".join(p for p in parts if p).strip()
