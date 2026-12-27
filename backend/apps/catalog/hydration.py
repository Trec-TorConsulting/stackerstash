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
