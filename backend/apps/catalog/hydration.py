"""Persist available factual reference/enrichment onto CollectionItem (one-stop shop)."""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any

from apps.catalog.models import CollectionItem

logger = logging.getLogger(__name__)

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
    "key_date_tier",
    "survival_estimate_total",
    "survival_estimate_ms65",
    "vam_number",
    "fs_number",
    "breen_number",
    "overton_number",
    "sheldon_number",
    "coneca_number",
    "snow_number",
    "attribution_status",
    "error_classification",
    "pmd_type",
    "static_ref_key",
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
    from apps.catalog.attribution import (
        ATTRIBUTION_CODE_FIELDS,
        ATTRIBUTION_TRACKED_FIELDS,
        normalize_attribution_code,
    )
    from apps.catalog.locks import is_field_locked

    if field == "is_key_date":
        if value is None:
            return False
    elif _empty(value):
        return False
    if field in ATTRIBUTION_TRACKED_FIELDS and item.attribution_status == CollectionItem.AttributionStatus.PMD_RULED_OUT:
        return False
    if provenance.get(field) == "USER" or is_field_locked(item, field):
        return False
    current = getattr(item, field, None)
    # Only fill empties, or replace AI / same-source values — never clobber PCGS/STATIC/etc.
    is_default_enum = (
        (field == "attribution_status" and current == CollectionItem.AttributionStatus.UNCHECKED)
        or (field in {"error_classification", "pmd_type"} and current == "NONE")
    )
    if (
        not is_default_enum
        and not _empty(current, field=field, provenance=provenance)
        and provenance.get(field) not in (None, "AI", source)
    ):
        return False
    if field in ATTRIBUTION_CODE_FIELDS:
        try:
            value = normalize_attribution_code(field, str(value))
        except ValueError:
            return False
        if not value:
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
    from apps.catalog.locks import is_item_locked

    provenance = dict(item.specs_provenance or {})
    if is_item_locked(item):
        return {"updated_fields": [], "provenance": provenance}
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
                    for cat_key, target_field in (
                        ("FS", "fs_number"),
                        ("VAM", "vam_number"),
                        ("Overton", "overton_number"),
                        ("O", "overton_number"),
                        ("Sheldon", "sheldon_number"),
                        ("S", "sheldon_number"),
                        ("CONECA", "coneca_number"),
                        ("Breen", "breen_number"),
                        ("Snow", "snow_number"),
                    ):
                        if cats.get(cat_key) and _set_if_allowed(item, target_field, cats.get(cat_key), source_tag, provenance):
                            updated_fields.append(target_field)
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
    if match.get("key"):
        specs.setdefault("static_ref_key", match["key"])
        if "catalog_numbers" not in specs:
            specs["catalog_numbers"] = {"static_ref_key": match["key"]}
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


def rollup_cert_population_to_static_reference(
    grading_service: str,
    cert_number: str,
    *,
    grade: str = "",
    catalog_ref_key: str = "",
    population: Any = None,
    population_higher: Any = None,
    asset_class: str = "COIN",
    source_name: str = "CERT_AUTHORITY",
) -> bool:
    """Non-destructively roll verified population figures into StaticGradingReference."""
    if population is None or population == "":
        return False
    try:
        pop_val = int(population)
    except (ValueError, TypeError):
        return False
    if pop_val < 0:
        return False
    pop_hi_val: int | None = None
    if population_higher not in (None, ""):
        try:
            parsed_hi = int(population_higher)
            if parsed_hi >= 0:
                pop_hi_val = parsed_hi
        except (ValueError, TypeError):
            pop_hi_val = None

    from apps.catalog.reference_models import StaticGradingReference

    svc = (grading_service or "").strip().upper()
    ref_key = f"pop_{svc.lower()}_{cert_number}"[:120]
    existing = StaticGradingReference.objects.filter(ref_key=ref_key).first()
    if existing is not None:
        changed = False
        if existing.total_population != pop_val:
            existing.total_population = pop_val
            changed = True
        if pop_hi_val is not None and existing.population_higher != pop_hi_val:
            existing.population_higher = pop_hi_val
            changed = True
        if grade and not existing.grade:
            existing.grade = grade[:32]
            changed = True
        if catalog_ref_key and not existing.catalog_ref_key:
            existing.catalog_ref_key = catalog_ref_key[:120]
            changed = True
        if changed:
            existing.source_name = source_name[:64]
            existing.save()
        return changed

    StaticGradingReference.objects.create(
        ref_key=ref_key,
        record_kind=StaticGradingReference.RecordKind.POPULATION,
        grading_service=svc[:20],
        asset_class=asset_class,
        catalog_ref_key=(catalog_ref_key or cert_number)[:120],
        grade=grade[:32],
        total_population=pop_val,
        population_higher=pop_hi_val,
        source_name=source_name[:64],
    )
    return True


_CERT_AUTHORITY_FIELDS = (
    "title",
    "year",
    "denomination",
    "series",
    "grade",
    "country",
    "mint_mark",
    "variety",
    "composition",
    "mintage",
    "gross_weight_grams",
    "diameter_mm",
    "edge_type",
    "designer",
)


def apply_cert_verification_to_item(
    item: CollectionItem,
    result_dict: dict[str, Any] | None,
    *,
    save: bool = False,
) -> dict[str, Any]:
    """Persist authority cert verification metadata and non-USER facts onto item."""
    from apps.catalog.locks import is_item_locked

    if not isinstance(result_dict, dict) or is_item_locked(item):
        return {"updated_fields": [], "status": item.cert_verification_status or ""}

    from django.utils import timezone

    from apps.valuation.cert_authorities import (
        _norm_denomination,
        _norm_grade,
        _norm_mint_mark,
        _norm_year,
    )

    status = str(result_dict.get("cert_verification_status") or "").upper()
    if not status:
        if result_dict.get("grade") and (
            result_dict.get("title") or result_dict.get("year") or result_dict.get("denomination")
        ):
            status = "VERIFIED"
        else:
            status = "UNVERIFIED"

    source = str(result_dict.get("cert_verification_source") or result_dict.get("source") or item.grading_service or "")[:64]
    url = str(result_dict.get("cert_verification_url") or result_dict.get("verification_url") or "")[:512]
    specs = result_dict.get("specs") if isinstance(result_dict.get("specs"), dict) else {}
    provenance = dict(item.specs_provenance or {})
    attrs = dict(item.attributes or {})
    updated_fields: list[str] = []

    warnings = [str(w) for w in (result_dict.get("warnings") or []) if str(w).strip()]
    discrepancies = list(result_dict.get("discrepancies") or [])

    if status in {"VERIFIED", "MISMATCH"}:
        norm_map = {
            "grade": _norm_grade,
            "year": _norm_year,
            "denomination": _norm_denomination,
            "mint_mark": _norm_mint_mark,
        }
        source_tag = source or item.grading_service or "CERT_AUTHORITY"
        for field_name in _CERT_AUTHORITY_FIELDS:
            val = result_dict.get(field_name) if result_dict.get(field_name) not in (None, "") else specs.get(field_name)
            if _empty(val):
                continue
            current = getattr(item, field_name, None)
            if provenance.get(field_name) == "USER":
                if not _empty(current):
                    norm_fn = norm_map.get(field_name)
                    cur_cmp = norm_fn(str(current)) if norm_fn else str(current).strip().lower()
                    new_cmp = norm_fn(str(val)) if norm_fn else str(val).strip().lower()
                    if cur_cmp != new_cmp:
                        status = "MISMATCH"
                        disc = {
                            "field": field_name,
                            "claimed": str(current),
                            "authoritative": str(val),
                        }
                        if disc not in discrepancies:
                            discrepancies.append(disc)
                        warn = (
                            f"Cert mismatch on USER-locked {field_name}: kept '{current}', "
                            f"{item.grading_service} reports '{val}'."
                        )
                        if warn not in warnings:
                            warnings.append(warn)
                continue
            model_field = CollectionItem._meta.get_field(field_name)
            max_len = getattr(model_field, "max_length", None)
            coerced: Any = val
            if max_len and isinstance(val, str):
                coerced = val.strip()[:max_len]
            elif model_field.get_internal_type() == "DecimalField" and not isinstance(val, Decimal):
                coerced = Decimal(str(val))
            elif model_field.get_internal_type() in {"PositiveBigIntegerField", "PositiveIntegerField", "IntegerField"}:
                coerced = int(val)
            if current != coerced:
                setattr(item, field_name, coerced)
                provenance[field_name] = source_tag
                updated_fields.append(field_name)

        cats = result_dict.get("catalog_numbers") or specs.get("catalog_numbers")
        if isinstance(cats, dict) and cats and provenance.get("catalog_numbers") != "USER":
            merged_cats = dict(item.catalog_numbers or {})
            merged_cats.update({str(k): str(v) for k, v in cats.items() if v not in (None, "")})
            if merged_cats != (item.catalog_numbers or {}):
                item.catalog_numbers = merged_cats
                provenance["catalog_numbers"] = source_tag
                updated_fields.append("catalog_numbers")

        for attr_key, src_val in (
            ("designation", result_dict.get("designation") or specs.get("designation")),
            ("population", result_dict.get("population") if result_dict.get("population") is not None else specs.get("total_population")),
            ("population_higher", result_dict.get("population_higher") if result_dict.get("population_higher") is not None else specs.get("population_higher")),
            ("official_images", result_dict.get("official_images") or specs.get("official_images")),
        ):
            if src_val not in (None, "", [], {}) and attrs.get(attr_key) != src_val:
                attrs[attr_key] = src_val
                updated_fields.append(attr_key)

        pop_val = attrs.get("population")
        if pop_val is not None:
            try:
                pop_int = int(pop_val)
                if pop_int >= 0 and item.cert_population != pop_int:
                    item.cert_population = pop_int
                    updated_fields.append("cert_population")
            except (TypeError, ValueError):
                pass
            pop_hi_raw = attrs.get("population_higher")
            if pop_hi_raw not in (None, ""):
                try:
                    pop_hi_int = int(pop_hi_raw)
                    if pop_hi_int >= 0 and item.cert_population_higher != pop_hi_int:
                        item.cert_population_higher = pop_hi_int
                        updated_fields.append("cert_population_higher")
                except (TypeError, ValueError):
                    pass
            cats_dict = item.catalog_numbers if isinstance(item.catalog_numbers, dict) else {}
            cat_ref = str(cats_dict.get("PCGS") or cats_dict.get("PSA_SPEC") or cats_dict.get("static_ref_key") or "")
            asset_cls = (
                "CARD"
                if item.is_card_item
                else ("PAPER" if item.category == CollectionItem.Category.PAPER else "COIN")
            )
            rollup_cert_population_to_static_reference(
                item.grading_service,
                item.cert_number,
                grade=item.grade,
                catalog_ref_key=cat_ref,
                population=pop_val,
                population_higher=attrs.get("population_higher"),
                asset_class=asset_cls,
                source_name=f"{source_tag}_ROLLUP",
            )

    if warnings:
        attrs["cert_warnings"] = warnings
    if discrepancies:
        attrs["cert_discrepancies"] = discrepancies

    if status in {"VERIFIED", "MISMATCH", "NOT_FOUND"}:
        if item.cert_verification_status != status:
            item.cert_verification_status = status
            updated_fields.append("cert_verification_status")
        item.cert_verified_at = timezone.now()
        if item.cert_verification_source != source:
            item.cert_verification_source = source
            updated_fields.append("cert_verification_source")
    elif not item.cert_verification_status:
        item.cert_verification_status = "UNVERIFIED"
        updated_fields.append("cert_verification_status")

    if url and item.cert_verification_url != url:
        item.cert_verification_url = url
        updated_fields.append("cert_verification_url")

    item.specs_provenance = provenance
    item.attributes = attrs
    if save:
        item.save()
    return {"updated_fields": sorted(set(updated_fields)), "status": item.cert_verification_status}


def confirm_slab_item_certification(
    item: CollectionItem,
    workspace: Any,
    *,
    force: bool = False,
    save: bool = False,
) -> dict[str, Any]:
    """Confirm an unverified or stale slab item against its grading authority (Stage C)."""
    from datetime import timedelta

    from django.utils import timezone

    if not item.cert_number or item.grading_service in ("", CollectionItem.GradingService.NONE):
        return {"updated_fields": [], "status": item.cert_verification_status or ""}

    if (
        not force
        and item.cert_verification_status in {"VERIFIED", "MISMATCH"}
        and item.cert_verified_at is not None
        and item.cert_verified_at > timezone.now() - timedelta(days=30)
    ):
        return {"updated_fields": [], "status": item.cert_verification_status}

    from apps.accounts.models import ProviderCredential, resolve_workspace_secret
    from apps.valuation.providers import lookup_cert_metadata

    cert_res = lookup_cert_metadata(
        item.grading_service,
        item.cert_number,
        pcgs_token=resolve_workspace_secret(workspace, ProviderCredential.Provider.PCGS) or None,
        psa_token=resolve_workspace_secret(workspace, ProviderCredential.Provider.PSA_API_TOKEN) or None,
        ngc_token=resolve_workspace_secret(workspace, ProviderCredential.Provider.NGC) or None,
        workspace=workspace,
        claimed={
            "grade": item.grade,
            "year": item.year,
            "denomination": item.denomination,
            "mint_mark": item.mint_mark,
        },
    )
    return apply_cert_verification_to_item(item, cert_res, save=save)


_ALLOY_SG_TARGETS: tuple[tuple[str, Decimal], ...] = (
    ("titanium", Decimal("4.54")),
    ("9999 gold", Decimal("19.32")),
    ("999 gold", Decimal("19.32")),
    ("24k", Decimal("19.32")),
    ("22k", Decimal("17.70")),
    ("90% gold", Decimal("17.18")),
    ("91.67%", Decimal("17.70")),
    ("platinum", Decimal("21.45")),
    ("palladium", Decimal("12.02")),
    ("9999 silver", Decimal("10.49")),
    ("999 silver", Decimal("10.49")),
    (".999", Decimal("10.49")),
    ("fine silver", Decimal("10.49")),
    ("90% silver", Decimal("10.31")),
    ("80% silver", Decimal("10.17")),
    ("72% silver", Decimal("10.05")),
    ("40% silver", Decimal("9.53")),
    ("35% silver", Decimal("9.35")),
    ("zinc", Decimal("7.14")),
    ("steel", Decimal("7.85")),
    ("copper", Decimal("8.96")),
    ("brass", Decimal("8.53")),
    ("bronze", Decimal("8.80")),
    ("nickel", Decimal("8.90")),
    ("clad", Decimal("8.92")),
)

_COUNTRY_SINGLE_MINT_TO_NAME: dict[str, dict[str, str]] = {
    "US": {
        "P": "U.S. Mint",
        "D": "U.S. Mint",
        "S": "U.S. Mint",
        "W": "U.S. Mint",
        "O": "U.S. Mint",
        "CC": "U.S. Mint",
    },
    "MX": {
        "M": "Mexican Mint",
        "MO": "Mexican Mint",
    },
    "DE": {
        "A": "Staatliche Münze Berlin",
        "D": "Bayerisches Hauptmünzamt (Munich)",
        "F": "Staatliche Münze Stuttgart",
        "G": "Staatliche Münze Karlsruhe",
        "J": "Hamburgische Münze",
    },
}


def _resolve_single_mint_name(mint_mark: str, country: str, title: str = "") -> str | None:
    import re

    mm = (mint_mark or "").strip().upper()
    if not mm:
        return None
    country_u = (country or "").strip().upper()
    title_u = (title or "").strip().upper()
    if re.search(r"\b(?:GERMANY|GERMAN|DEUTSCHLAND|DEUTSCHES|THIRD\s+REICH|WEIMAR)\b", country_u):
        return _COUNTRY_SINGLE_MINT_TO_NAME["DE"].get(mm)
    if "MEX" in country_u or (not country_u and ("LIBERTAD" in title_u or "PESO" in title_u)):
        return _COUNTRY_SINGLE_MINT_TO_NAME["MX"].get(mm)
    if re.search(r"\b(?:UNITED\s+STATES|U\.?S\.?A?|AMERICA)\b", country_u):
        return _COUNTRY_SINGLE_MINT_TO_NAME["US"].get(mm)
    return None


def _infer_sg_target(item: CollectionItem) -> Decimal | None:
    comp = (item.composition or "").lower()
    title = (item.title or "").lower()
    blob = f"{comp} {title}"
    metal = (item.metal_type or "").upper()
    if "titanium" in blob:
        return Decimal("4.54")
    for token, sg in _ALLOY_SG_TARGETS:
        if token in comp:
            return sg
    if metal == "GOLD":
        if item.purity and Decimal(str(item.purity)) >= Decimal("0.99"):
            return Decimal("19.32")
        if item.purity and Decimal(str(item.purity)) >= Decimal("0.91"):
            return Decimal("17.70")
        return Decimal("17.18")
    if metal == "SILVER":
        if item.purity and Decimal(str(item.purity)) >= Decimal("0.99"):
            return Decimal("10.49")
        if item.purity and Decimal(str(item.purity)) >= Decimal("0.88"):
            return Decimal("10.31")
        if item.purity and Decimal(str(item.purity)) >= Decimal("0.38"):
            return Decimal("9.53")
        return Decimal("10.49")
    if metal == "PLATINUM":
        return Decimal("21.45")
    if metal == "PALLADIUM":
        return Decimal("12.02")
    if metal == "COPPER":
        return Decimal("8.96")
    for token, sg in _ALLOY_SG_TARGETS:
        if token in title:
            return sg
    return None


_CMC_INDEX_CACHE: dict[str, Any] | None = None


def _load_coin_master_index() -> dict[str, Any]:
    global _CMC_INDEX_CACHE
    if _CMC_INDEX_CACHE is not None:
        return _CMC_INDEX_CACHE
    import json
    from pathlib import Path

    from apps.catalog.reference_matching import build_coin_master_index

    rows: list[dict[str, Any]] = []
    cmc_path = Path(__file__).resolve().parent / "fixtures" / "reference" / "compiled" / "chunks" / "coin_master_catalog.json"
    if cmc_path.exists():
        try:
            loaded = json.loads(cmc_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                rows = loaded
        except Exception as exc:
            logger.debug("Failed loading coin_master_catalog index: %s", exc)
    _CMC_INDEX_CACHE = build_coin_master_index(rows)
    return _CMC_INDEX_CACHE


def _lookup_coin_master_row(series: str, title: str, year: str, mint_mark: str) -> dict[str, Any] | None:
    from apps.catalog.reference_matching import lookup_coin_master_candidate

    idx = _load_coin_master_index()
    return lookup_coin_master_candidate(
        idx,
        series=series or "",
        title=title or "",
        year=year or "",
        mint_mark=mint_mark or "",
    )


def enrich_item_from_new_corpus_fields(
    item: CollectionItem,
    *,
    save: bool = False,
) -> dict[str, Any]:
    """Deterministically populate 0.20.29–0.20.36 fields on a CollectionItem without AI.

    Respects ``is_item_locked`` and ``USER`` provenance entries.
    """
    import re

    from apps.catalog.locks import is_item_locked

    if is_item_locked(item):
        return {"updated_fields": [], "provenance": dict(item.specs_provenance or {})}

    provenance = dict(item.specs_provenance or {})
    attrs = dict(item.attributes or {})
    updated: list[str] = []

    def _set(field: str, value: Any, source: str = "CORPUS", *, allow_replace_default: bool = False) -> None:
        if value in (None, "", []):
            return
        if provenance.get(field) == "USER":
            return
        cur = getattr(item, field, None)
        if allow_replace_default:
            if cur not in (None, "", "NONE", "UNKNOWN", "UNVERIFIED", "COMMON", [], False):
                return
        elif cur not in (None, "", [], False):
            return
        if field == "specific_gravity_target" or field == "weight_tolerance_g" or field == "ping_frequency_hz_target":
            value = Decimal(str(value))
        elif field in {"survival_estimate_total", "survival_estimate_ms65"}:
            value = int(value)
        elif field == "is_key_date" or field == "is_star_note" or field == "is_sealed_assay":
            value = bool(value)
        elif hasattr(item._meta.get_field(field), "max_length"):
            ml = item._meta.get_field(field).max_length
            if ml and isinstance(value, str):
                value = value.strip()[:ml]
        if cur != value:
            setattr(item, field, value)
            provenance[field] = source
            updated.append(field)

    # 1. Clean 1-char mint_or_refiner values on coins/slabs/rounds (strictly scoped by country)
    ref_raw = (item.mint_or_refiner or "").strip()
    resolved_mint_name = (
        _resolve_single_mint_name(ref_raw, item.country or "", item.title or "")
        if len(ref_raw) == 1
        else None
    )
    if (
        resolved_mint_name
        and item.category in (
            CollectionItem.Category.COIN,
            CollectionItem.Category.SLAB,
            CollectionItem.Category.ROUND,
        )
        and provenance.get("mint_or_refiner") != "USER"
    ):
        mm = ref_raw.upper()
        if not (item.mint_mark or "").strip() and provenance.get("mint_mark") != "USER":
            item.mint_mark = mm
            provenance["mint_mark"] = "CORPUS"
            updated.append("mint_mark")
        if mm != "B":
            item.mint_or_refiner = resolved_mint_name
            provenance["mint_or_refiner"] = "CORPUS"
            updated.append("mint_or_refiner")

    # 2. Coins & Slabs: physical auth targets, survival/key-date tier, transition alert, grading modifiers
    if item.category in (CollectionItem.Category.COIN, CollectionItem.Category.SLAB, CollectionItem.Category.ROUND):
        try:
            from apps.catalog.reference_data.authentication import (
                get_physical_profile_for_item,
                has_measured_acoustic_profile,
            )

            prof = get_physical_profile_for_item(
                title=item.title or "",
                series=item.series or "",
                year=item.year or "",
                metal_type=item.metal_type or "",
            )
            if prof:
                if prof.get("weight_g") and not item.gross_weight_grams:
                    _set("gross_weight_grams", Decimal(str(prof["weight_g"])), "AUTH_PROFILE")
                if prof.get("diameter_mm") and not item.diameter_mm:
                    _set("diameter_mm", Decimal(str(prof["diameter_mm"])), "AUTH_PROFILE")
                if prof.get("thickness_mm") and not item.thickness_mm:
                    _set("thickness_mm", Decimal(str(prof["thickness_mm"])), "AUTH_PROFILE")
                if prof.get("weight_tolerance_g"):
                    _set("weight_tolerance_g", prof["weight_tolerance_g"], "AUTH_PROFILE")
                if has_measured_acoustic_profile(prof):
                    _set("ping_frequency_hz_target", prof["f1_hz"], "AUTH_PROFILE")
                if prof.get("sg_target") or prof.get("sg"):
                    _set("specific_gravity_target", prof.get("sg_target") or prof.get("sg"), "AUTH_PROFILE")
                if prof.get("edge_type"):
                    _set("edge_type", prof["edge_type"], "AUTH_PROFILE")
        except Exception as exc:
            logger.debug("Auth profile enrichment skipped for %s: %s", item.id, exc)

        sg_fallback = _infer_sg_target(item)
        if sg_fallback is not None:
            _set("specific_gravity_target", sg_fallback, "ALLOY_SG")

        if item.gross_weight_grams and not item.weight_tolerance_g:
            tol_pct = 0.005 if float(item.gross_weight_grams) >= 100 else 0.015
            _set("weight_tolerance_g", round(float(item.gross_weight_grams) * tol_pct, 4), "ALLOY_TOL")

        if item.magnetic_response in ("", "UNKNOWN", None) and (item.metal_type or "").upper() in {
            "SILVER",
            "GOLD",
            "PLATINUM",
            "PALLADIUM",
            "COPPER",
        }:
            _set("magnetic_response", "NON_MAGNETIC", "ALLOY_SPEC", allow_replace_default=True)

        # StaticNumismaticSpec survival & key-date tier
        if item.static_ref_key:
            try:
                from apps.catalog.reference_models import StaticNumismaticSpec

                spec = StaticNumismaticSpec.objects.filter(ref_key=item.static_ref_key).first()
                if spec:
                    if spec.mintage and not item.mintage:
                        _set("mintage", spec.mintage, "STATIC")
                    if getattr(spec, "survival_estimate_total", None):
                        _set("survival_estimate_total", spec.survival_estimate_total, "STATIC")
                    if getattr(spec, "survival_estimate_ms65", None):
                        _set("survival_estimate_ms65", spec.survival_estimate_ms65, "STATIC")
                    if spec.is_key_date and not item.is_key_date:
                        _set("is_key_date", True, "STATIC")
                    if spec.is_key_date:
                        _set("key_date_tier", "KEY", "STATIC", allow_replace_default=True)
                    if spec.diameter_mm and not item.diameter_mm:
                        _set("diameter_mm", spec.diameter_mm, "STATIC")
                    if spec.thickness_mm and not item.thickness_mm:
                        _set("thickness_mm", spec.thickness_mm, "STATIC")
                    if spec.edge_type and not item.edge_type:
                        _set("edge_type", spec.edge_type, "STATIC")
            except Exception as exc:
                logger.debug("Static spec enrichment skipped for %s: %s", item.id, exc)

        # Key-date tier heuristic & compiled coin_master_catalog fallback (mintage + survival)
        if not item.mintage or not item.survival_estimate_total or item.key_date_tier in ("", "COMMON", None):
            cmc_row = _lookup_coin_master_row(item.series or "", item.title or "", item.year or "", item.mint_mark or "")
            if cmc_row:
                om = cmc_row.get("original_mintage")
                if om and int(om) > 0 and not item.mintage:
                    _set("mintage", int(om), "CMC")
                st = cmc_row.get("survival_estimate_total")
                if st and int(st) > 0 and not item.survival_estimate_total:
                    _set("survival_estimate_total", int(st), "CMC")
                sm = cmc_row.get("survival_estimate_ms")
                if sm and int(sm) > 0 and not item.survival_estimate_ms65:
                    _set("survival_estimate_ms65", int(sm), "CMC")
                tier = str(cmc_row.get("key_date_tier") or "").upper()
                if tier in ("KEY", "KEY_DATE"):
                    _set("is_key_date", True, "CMC")
                    _set("key_date_tier", "KEY", "CMC", allow_replace_default=True)
                elif tier == "SEMI_KEY":
                    _set("key_date_tier", "SEMI_KEY", "CMC", allow_replace_default=True)
                elif tier == "BETTER_DATE":
                    _set("key_date_tier", "BETTER_DATE", "CMC", allow_replace_default=True)

        if item.is_key_date and item.key_date_tier in ("", "COMMON", None):
            _set("key_date_tier", "KEY", "CORPUS", allow_replace_default=True)

        # Transition variant detection
        try:
            from apps.catalog.reference_data.constants import detect_transition_year_metal

            tr = detect_transition_year_metal(
                series=item.series or item.title or "",
                year=item.year or "",
                weight_g=float(item.gross_weight_grams) if item.gross_weight_grams else None,
            )
            if isinstance(tr, dict) and tr.get("variant"):
                _set("transition_variant", str(tr["variant"]), "TRANSITION")
        except Exception as exc:
            logger.debug("Transition enrichment skipped for %s: %s", item.id, exc)

        # Grading modifiers & slab generation
        try:
            from apps.catalog.reference_data.grading import extract_grade_modifiers

            mods = extract_grade_modifiers(
                item.grade or "",
                f"{item.variety or ''} {item.notes or ''}",
                category=item.category,
            )
            if mods.get("numeric_grade") is not None:
                _set("numeric_grade", mods["numeric_grade"], "GRADE_PARSE")
            if mods.get("strike_designation") and mods["strike_designation"] != "NONE":
                _set("strike_designation", mods["strike_designation"], "GRADE_PARSE", allow_replace_default=True)
            if mods.get("color_designation") and mods["color_designation"] != "NONE":
                _set("color_designation", mods["color_designation"], "GRADE_PARSE", allow_replace_default=True)
            if mods.get("is_details_grade") and not item.is_details_grade:
                item.is_details_grade = True
                provenance["is_details_grade"] = "GRADE_PARSE"
                updated.append("is_details_grade")
            if mods.get("details_reason") and mods["details_reason"] != "NONE":
                _set("details_reason", mods["details_reason"], "GRADE_PARSE", allow_replace_default=True)
            if mods.get("cac_sticker") and mods["cac_sticker"] != "NONE":
                _set("cac_sticker", mods["cac_sticker"], "GRADE_PARSE", allow_replace_default=True)
            if mods.get("slab_generation"):
                _set("slab_generation", mods["slab_generation"], "GRADE_PARSE")
        except Exception as exc:
            logger.debug("Grade modifier enrichment skipped for %s: %s", item.id, exc)

        if item.category == CollectionItem.Category.SLAB and not item.slab_generation:
            svc = (item.grading_service or "").upper()
            cert = (item.cert_number or "").strip()
            if svc == "PCGS" and cert:
                _set("slab_generation", "PCGS_GOLD_SHIELD_NFC" if len(cert) >= 8 else "PCGS_LEGACY", "SLAB_RULE")
            elif svc == "NGC" and cert:
                _set("slab_generation", "NGC_GEN6_HOLOGRAM" if "-" in cert or len(cert) >= 8 else "NGC_LEGACY", "SLAB_RULE")
            elif svc == "CACG":
                _set("slab_generation", "CACG_MODERN", "SLAB_RULE")
            elif svc == "ICG":
                _set("slab_generation", "ICG_MODERN", "SLAB_RULE")
            elif svc == "ANACS":
                _set("slab_generation", "ANACS_YELLOW_MODERN", "SLAB_RULE")

    # 3. Bullion Bars & Rounds: LBMA refiner normalization, assay card flag, SG target
    if item.category in (CollectionItem.Category.BAR, CollectionItem.Category.ROUND):
        try:
            from apps.catalog.reference_data.refiners import lookup_refiner_stamp

            ref = lookup_refiner_stamp(f"{item.title or ''} {item.mint_or_refiner or ''} {item.series or ''}")
            if ref:
                _set("refiner_id", ref.get("refiner_id") or "", "REFINER_REG")
                _set("refiner_accreditation", ref.get("refiner_accreditation") or "", "REFINER_REG", allow_replace_default=True)
                _set("bar_dimensions_mm", ref.get("bar_dimensions_mm") or "", "REFINER_REG")
                if not (item.mint_or_refiner or "").strip() and ref.get("canonical_name"):
                    _set("mint_or_refiner", ref["canonical_name"], "REFINER_REG")
        except Exception as exc:
            logger.debug("Refiner enrichment skipped for %s: %s", item.id, exc)
        sg_b = _infer_sg_target(item)
        if sg_b is not None:
            _set("specific_gravity_target", sg_b, "ALLOY_SG")
        if item.gross_weight_grams and not item.weight_tolerance_g:
            tol_pct = 0.005 if float(item.gross_weight_grams) >= 100 else 0.015
            _set("weight_tolerance_g", round(float(item.gross_weight_grams) * tol_pct, 4), "ALLOY_TOL")
        blob_l = f"{item.title or ''} {item.notes or ''}".lower()
        if ("assay" in blob_l or "sealed" in blob_l) and not item.is_sealed_assay:
            _set("is_sealed_assay", True, "CORPUS")

    # 4. Paper Currency & Goldbacks
    if item.category == CollectionItem.Category.PAPER or "goldback" in (item.title or "").lower():
        try:
            from apps.catalog.goldback import is_goldback_text, parse_goldback_denomination

            if is_goldback_text(item.title, item.series, item.taxonomy_path):
                parsed_gb = parse_goldback_denomination(item.title, item.series)
                if isinstance(parsed_gb, dict) and parsed_gb.get("state"):
                    _set("goldback_state", str(parsed_gb["state"]).upper()[:40], "GOLDBACK")
                else:
                    for st in (
                        "UTAH", "NEVADA", "NEW HAMPSHIRE", "WYOMING", "SOUTH DAKOTA",
                        "FLORIDA", "OKLAHOMA", "ARIZONA", "TEXAS", "COLORADO", "IDAHO", "MONTANA",
                    ):
                        if st.lower() in f"{item.title or ''} {item.series or ''}".lower():
                            _set("goldback_state", st, "GOLDBACK")
                            break
        except Exception as exc:
            logger.debug("Goldback enrichment skipped for %s: %s", item.id, exc)
        if item.serial_number:
            try:
                from apps.catalog.reference_data.banknote_guru import analyze_us_serial, lookup_star_note_run

                analysis = analyze_us_serial(item.serial_number)
                if isinstance(analysis, dict):
                    m_frb = re.match(r"^[A-Z]?([A-L])\d{8}", (item.serial_number or "").strip().upper())
                    dist_code = m_frb.group(1) if m_frb else (item.frb_district or "")
                    if m_frb:
                        _set("frb_district", m_frb.group(1), "BEP")
                    if analysis.get("is_star_note") or "*" in (item.serial_number or "") or "star" in (item.title or "").lower():
                        _set("is_star_note", True, "BEP")
                        digits_m = re.search(r"(\d{1,8})", item.serial_number or "")
                        serial_int = int(digits_m.group(1)) if digits_m else None
                        series_cand = item.series_year or item.year or ""
                        m_sy = re.search(r"\b(19\d{2}[-\s]?[A-H]|20\d{2}[-\s]?[A-H]?)\b", item.title or "", re.I)
                        if m_sy:
                            series_cand = m_sy.group(1).replace(" ", "")
                        denom_cand = (item.denomination or "").strip()
                        if serial_int is not None and serial_int > 0 and series_cand and denom_cand:
                            star = lookup_star_note_run(
                                series_cand,
                                denom_cand,
                                dist_code,
                                serial_int,
                                block=str(analysis.get("prefix") or ""),
                            )
                            if isinstance(star, dict) and star.get("star_note_rarity_tier"):
                                _set("star_note_rarity_tier", star["star_note_rarity_tier"], "BEP", allow_replace_default=True)
            except Exception as exc:
                logger.debug("Banknote serial enrichment skipped for %s: %s", item.id, exc)
        if item.year and not item.series_year:
            _set("series_year", item.year, "CORPUS")
        if "silver certificate" in (item.title or "").lower():
            _set("seal_color", "BLUE", "BEP")
        elif "federal reserve note" in (item.title or "").lower():
            _set("seal_color", "GREEN", "BEP")
        elif "united states note" in (item.title or "").lower() or "red seal" in (item.title or "").lower():
            _set("seal_color", "RED", "BEP")

    # 5. Trading Cards: bidirectional sync between attributes JSON and indexed columns
    if item.category == CollectionItem.Category.CARD:
        for attr_key, col_name in (
            ("card_game", "card_game"),
            ("set_name", "set_name"),
            ("set_code", "set_code"),
            ("card_number", "card_number"),
            ("rarity", "card_rarity"),
            ("card_rarity", "card_rarity"),
            ("card_finish", "card_finish"),
            ("card_edition", "card_edition"),
            ("language", "card_language"),
            ("card_language", "card_language"),
            ("raw_condition", "raw_condition"),
        ):
            attr_val = attrs.get(attr_key)
            col_val = getattr(item, col_name, "")
            if attr_val and not col_val:
                _set(col_name, attr_val, "ATTR_SYNC")
            elif col_val and not attr_val:
                attrs[attr_key] = col_val
        t_blob = f"{item.title or ''} {item.series or ''}"
        t_low = t_blob.lower()
        if not item.card_game:
            if any(k in t_low for k in ("pokemon", "pokémon", "charizard", "pikachu")):
                _set("card_game", "POKEMON", "CORPUS")
            elif any(k in t_low for k in ("magic:", "mtg", "planeswalker")):
                _set("card_game", "MTG", "CORPUS")
            elif any(k in t_low for k in ("yu-gi-oh", "yugioh")):
                _set("card_game", "YUGIOH", "CORPUS")
            elif any(k in t_low for k in ("nfl", "football", "quarterback", "eagles", "topps football", "panini football")):
                _set("card_game", "FOOTBALL", "CORPUS")
            elif any(k in t_low for k in ("mlb", "baseball", "ohtani", "panini prizm baseball")):
                _set("card_game", "BASEBALL", "CORPUS")
            elif any(k in t_low for k in ("nba", "basketball")):
                _set("card_game", "BASKETBALL", "CORPUS")
        if not item.card_number:
            m_num = re.search(r"#([A-Za-z0-9-]+)", item.title or "")
            if m_num:
                _set("card_number", m_num.group(1), "CORPUS")
        if not item.set_name and item.year:
            for brand in ("Topps Chrome", "Topps", "Panini Prizm", "Panini", "Bowman", "Donruss", "Upper Deck"):
                if brand.lower() in t_low:
                    _set("set_name", f"{item.year} {brand}", "CORPUS")
                    break
        # Fallback lookup against compiled tcg_packs/*.json for cards
        if not item.card_game or not item.card_rarity or not item.set_code:
            tcg_hit = _lookup_compiled_tcg_card(
                item.set_code or "",
                item.card_number or "",
                item.title or "",
                card_game=item.card_game or "",
                set_name=item.set_name or "",
                year=item.year or "",
            )
            if tcg_hit:
                _set("card_game", tcg_hit["card_game"], "TCG_PACK")
                _set("set_code", tcg_hit["set_code"], "TCG_PACK")
                _set("card_number", tcg_hit["card_number"], "TCG_PACK")
                _set("card_rarity", tcg_hit["rarity"], "TCG_PACK")
                if not item.set_name:
                    _set("set_name", tcg_hit["set_code"].upper(), "TCG_PACK")

    item.specs_provenance = provenance
    item.attributes = attrs
    if save and updated:
        item.save()
    return {"updated_fields": sorted(set(updated)), "provenance": provenance}


_TCG_PACK_CACHE: dict[str, Any] | None = None


def _lookup_compiled_tcg_card(
    set_code: str,
    card_number: str,
    title: str,
    *,
    card_game: str = "",
    set_name: str = "",
    year: str = "",
) -> dict[str, str] | None:
    import json
    from pathlib import Path

    from apps.catalog.reference_matching import match_card_candidates

    global _TCG_PACK_CACHE
    if _TCG_PACK_CACHE is None:
        by_key: dict[tuple[str, str], list[dict[str, str]]] = {}
        all_rows: list[dict[str, str]] = []
        packs_dir = Path(__file__).resolve().parent / "fixtures" / "reference" / "compiled" / "tcg_packs"
        manifest_path = packs_dir / "manifest.json"
        if manifest_path.exists():
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                game_map = {
                    "pokemon": "POKEMON",
                    "mtg": "MTG",
                    "yugioh": "YUGIOH",
                    "sports_nfl": "FOOTBALL",
                    "sports_mlb": "BASEBALL",
                    "sports_nba": "BASKETBALL",
                    "sports_nhl": "HOCKEY",
                    "sports_soccer": "SOCCER",
                }
                raw_packs = manifest.get("packs") or {}
                pack_iter = list(raw_packs.values()) if isinstance(raw_packs, dict) else list(raw_packs)
                for pack in pack_iter:
                    pid = str(pack.get("id") or "")
                    game = game_map.get(pid, pid.upper())
                    ppath = packs_dir / str(pack.get("file") or f"{pid}.json")
                    if not ppath.exists():
                        continue
                    pdata = json.loads(ppath.read_text(encoding="utf-8"))
                    for t in pdata.get("tuples") or []:
                        if isinstance(t, list) and len(t) >= 4:
                            rec = {
                                "card_game": game,
                                "set_code": str(t[0]),
                                "card_number": str(t[1]),
                                "card_name": str(t[2]),
                                "rarity": str(t[3]),
                            }
                            by_key.setdefault((str(t[0]).lower(), str(t[1]).lower()), []).append(rec)
                            all_rows.append(rec)
            except Exception as exc:
                logger.debug("Compiled TCG pack load skipped: %s", exc)
        _TCG_PACK_CACHE = {"by_key": by_key, "all_rows": all_rows}

    from apps.catalog.pokemon_crosswalk import equivalent_pokemon_set_codes

    sc_l = (set_code or "").strip().lower()
    cn_l = (card_number or "").strip().lower()
    if sc_l and cn_l:
        codes = equivalent_pokemon_set_codes(sc_l) if (not card_game or "pok" in card_game.lower()) else [sc_l]
        pool: list[dict[str, str]] = []
        for lc in codes:
            pool.extend(_TCG_PACK_CACHE["by_key"].get((lc, cn_l), []))
    else:
        pool = _TCG_PACK_CACHE["all_rows"]
    return match_card_candidates(
        pool,
        card_game=card_game,
        set_code=set_code,
        set_name=set_name,
        card_number=card_number,
        year=year,
        query_text=title,
    )
