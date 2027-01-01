import csv
import io
import json
import logging
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.http import StreamingHttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import File, Form, Query, Router, Schema, Status, UploadedFile
from ninja.errors import HttpError
from PIL import Image

from apps.accounts.auth import WorkspaceAuth, require_editor
from apps.accounts.models import (
    assert_can_add_active_items,
    get_remaining_active_item_slots,
)
from apps.valuation.valuation_math import liquidation_value_unit, quantize_money
from config.csv_safety import csv_safe_cell
from config.media_signing import build_signed_media_url

from .holds import HOLD_BLOCKED_STATUSES, assert_not_on_hold
from .image_processing import (
    _is_tight_slab_cutout,
    extract_coin_and_slab_images,
    generate_image_thumbnail,
    process_item_image,
    rotate_item_image,
)
from .image_variants import apply_variants, variant_storage_names
from .importer import (
    TARGET_FIELDS,
    import_mapped_csv,
    normalize_category,
    normalize_grading_service,
    normalize_metal_type,
    normalize_status,
    normalize_weight_unit,
    preview_csv,
)
from .models import CollectionItem, Container, ItemPhoto, PhotoUploadKey, TaxonomyNode
from .presets import ITEM_PRESETS
from .reference_api import reference_router
from .showcase_api import showcase_router
from .taxonomy import (
    apply_assignment,
    assignment_from_node,
    ensure_path,
    seed_taxonomy,
    serialize_tree,
)

logger = logging.getLogger(__name__)
catalog_router = Router(tags=["Catalog"], auth=WorkspaceAuth())
catalog_router.add_router("/reference", reference_router)
catalog_router.add_router("/showcases", showcase_router)

from apps.verification.api import verification_router  # noqa: E402

catalog_router.add_router("", verification_router)
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
_csv_safe_cell = csv_safe_cell


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class ContainerIn(Schema):
    name: str
    container_type: str = Container.ContainerType.BOX
    parent_id: UUID | None = None
    location_notes: str = ""


class ContainerOut(Schema):
    id: UUID
    name: str
    container_type: str
    parent_id: UUID | None
    location_notes: str
    direct_item_count: int
    total_item_count: int
    total_market_value: Decimal
    total_melt_value: Decimal
    children: list["ContainerOut"] = []


ContainerOut.model_rebuild()


class PhotoVariantOut(Schema):
    url: str
    width: int
    height: int
    bytes: int


class PhotoOut(Schema):
    id: UUID
    url: str
    thumbnail_url: str | None = None
    variants: dict[str, PhotoVariantOut] = {}
    placeholder: str | None = None
    label: str
    is_primary: bool
    sort_order: int
    width: int | None
    height: int | None
    verification_status: str
    verification_notes: list[str]
    is_locked: bool = False
    has_reversible_original: bool = False
    original_expires_at: datetime | None = None
    cleanup_status: str = "PENDING"
    cleaned_at: datetime | None = None
    created_at: datetime


class PhotoLockIn(Schema):
    is_locked: bool


class ItemIn(Schema):
    container_id: UUID | None = None
    category: str = CollectionItem.Category.COIN
    status: str = CollectionItem.Status.IN_COLLECTION
    title: str
    country: str = ""
    year: str = ""
    mint_or_refiner: str = ""
    denomination: str = ""
    series: str = ""
    quantity: int = 1
    metal_type: str = CollectionItem.MetalType.NONE
    weight_value: Decimal = Decimal("0")
    weight_unit: str = CollectionItem.WeightUnit.OZ_T
    purity: Decimal = Decimal("0.999000")
    grading_service: str = CollectionItem.GradingService.NONE
    cert_number: str = ""
    cert_verification_status: str = ""
    cert_verified_at: datetime | None = None
    cert_verification_source: str = ""
    cert_verification_url: str = ""
    grade: str = ""
    numeric_grade: Decimal | None = None
    photograde_user_grade: str = ""
    strike_designation: str = CollectionItem.StrikeDesignation.NONE
    color_designation: str = CollectionItem.ColorDesignation.NONE
    is_details_grade: bool = False
    details_reason: str = CollectionItem.DetailsReason.NONE
    surface_problems: list[str] = []
    cac_sticker: str = CollectionItem.CacSticker.NONE
    slab_stickers: list[dict[str, Any]] = []
    eye_appeal_tier: str = CollectionItem.EyeAppealTier.UNRATED
    slab_generation: str = ""
    slab_designation: str = ""
    estimated_grade: str = ""
    ai_confidence: float | None = None
    ai_enrichment_pending: bool = False
    serial_number: str = ""
    purchase_price: Decimal | None = None
    purchase_date: date | None = None
    vendor: str = ""
    sold_price: Decimal | None = None
    sold_date: date | None = None
    market_value_unit: Decimal = Decimal("0.00")
    buyback_spread_pct: Decimal | None = None
    valuation_source: str = CollectionItem.ValuationSource.MANUAL
    is_estimate: bool = False
    mint_mark: str = ""
    mintage: int | None = None
    is_key_date: bool = False
    key_date_tier: str = CollectionItem.KeyDateTier.COMMON
    survival_estimate_total: int | None = None
    survival_estimate_ms65: int | None = None
    cert_population: int | None = None
    cert_population_higher: int | None = None
    transition_variant: str = ""
    variety: str = ""
    vam_number: str = ""
    fs_number: str = ""
    breen_number: str = ""
    overton_number: str = ""
    sheldon_number: str = ""
    coneca_number: str = ""
    snow_number: str = ""
    attribution_status: str = CollectionItem.AttributionStatus.UNCHECKED
    error_classification: str = CollectionItem.ErrorClassification.NONE
    pmd_type: str = CollectionItem.PmdType.NONE
    static_ref_key: str = ""
    canonical_issue_id: str = ""
    canonical_type_id: str = ""
    error_type: str = ""
    pick_number: str = ""
    friedberg_number: str = ""
    fancy_serial_tags: list[str] = []
    frb_district: str = ""
    series_year: str = ""
    treasurer_signature: str = ""
    secretary_signature: str = ""
    seal_color: str = ""
    is_star_note: bool = False
    star_note_rarity_tier: str = CollectionItem.StarNoteRarityTier.NONE
    paper_quality_designation: str = CollectionItem.PaperQualityDesignation.NONE
    goldback_state: str = ""
    refiner_id: str = ""
    refiner_accreditation: str = CollectionItem.RefinerAccreditation.NONE
    assay_serial: str = ""
    is_sealed_assay: bool = False
    bar_dimensions_mm: str = ""
    variety_candidates: list[dict[str, Any]] = []
    composition: str = ""
    gross_weight_grams: Decimal | None = None
    diameter_mm: Decimal | None = None
    thickness_mm: Decimal | None = None
    edge_type: str = ""
    designer: str = ""
    catalog_numbers: dict[str, Any] = {}
    intake_source: str = CollectionItem.IntakeSource.MANUAL
    photo_verification_status: str = CollectionItem.PhotoVerificationStatus.NONE
    photo_verification_notes: list[str] = []
    auto_appraise: bool = True
    card_game: str = ""
    set_name: str = ""
    set_code: str = ""
    card_number: str = ""
    rarity: str = ""
    card_finish: str = ""
    card_edition: str = ""
    language: str = ""
    raw_condition: str = ""
    tags: list[str] = []
    attributes: dict[str, Any] = {}
    notes: str = ""
    taxonomy_path: str | None = None


class ItemPatch(Schema):
    hold_override_reason: str | None = None
    container_id: UUID | None = None
    category: str | None = None
    status: str | None = None
    title: str | None = None
    country: str | None = None
    year: str | None = None
    mint_or_refiner: str | None = None
    denomination: str | None = None
    series: str | None = None
    quantity: int | None = None
    metal_type: str | None = None
    weight_value: Decimal | None = None
    weight_unit: str | None = None
    purity: Decimal | None = None
    grading_service: str | None = None
    cert_number: str | None = None
    grade: str | None = None
    numeric_grade: Decimal | None = None
    photograde_user_grade: str | None = None
    strike_designation: str | None = None
    color_designation: str | None = None
    is_details_grade: bool | None = None
    details_reason: str | None = None
    surface_problems: list[str] | None = None
    cac_sticker: str | None = None
    slab_stickers: list[dict[str, Any]] | None = None
    eye_appeal_tier: str | None = None
    slab_generation: str | None = None
    slab_designation: str | None = None
    estimated_grade: str | None = None
    estimated_grade_range: str | None = None
    estimated_grade_rationale: str | None = None
    grading_upside_usd: Decimal | None = None
    ai_confidence: float | None = None
    ai_enrichment_pending: bool | None = None
    serial_number: str | None = None
    purchase_price: Decimal | None = None
    purchase_date: date | None = None
    vendor: str | None = None
    sold_price: Decimal | None = None
    sold_date: date | None = None
    market_value_unit: Decimal | None = None
    buyback_spread_pct: Decimal | None = None
    lock_market_value: bool | None = None
    valuation_source: str | None = None
    is_estimate: bool | None = None
    mint_mark: str | None = None
    mintage: int | None = None
    is_key_date: bool | None = None
    key_date_tier: str | None = None
    survival_estimate_total: int | None = None
    survival_estimate_ms65: int | None = None
    cert_population: int | None = None
    cert_population_higher: int | None = None
    transition_variant: str | None = None
    variety: str | None = None
    vam_number: str | None = None
    fs_number: str | None = None
    breen_number: str | None = None
    overton_number: str | None = None
    sheldon_number: str | None = None
    coneca_number: str | None = None
    snow_number: str | None = None
    attribution_status: str | None = None
    error_classification: str | None = None
    pmd_type: str | None = None
    static_ref_key: str | None = None
    error_type: str | None = None
    pick_number: str | None = None
    friedberg_number: str | None = None
    fancy_serial_tags: list[str] | None = None
    frb_district: str | None = None
    series_year: str | None = None
    treasurer_signature: str | None = None
    secretary_signature: str | None = None
    seal_color: str | None = None
    is_star_note: bool | None = None
    star_note_rarity_tier: str | None = None
    paper_quality_designation: str | None = None
    goldback_state: str | None = None
    refiner_id: str | None = None
    refiner_accreditation: str | None = None
    assay_serial: str | None = None
    is_sealed_assay: bool | None = None
    bar_dimensions_mm: str | None = None
    variety_candidates: list[dict[str, Any]] | None = None
    composition: str | None = None
    gross_weight_grams: Decimal | None = None
    diameter_mm: Decimal | None = None
    thickness_mm: Decimal | None = None
    edge_type: str | None = None
    designer: str | None = None
    catalog_numbers: dict[str, Any] | None = None
    sort_category: str | None = None
    sort_subcategory: str | None = None
    sort_override: bool | None = None
    taxonomy_path: str | None = None
    card_game: str | None = None
    set_name: str | None = None
    set_code: str | None = None
    card_number: str | None = None
    rarity: str | None = None
    card_finish: str | None = None
    card_edition: str | None = None
    language: str | None = None
    raw_condition: str | None = None
    tags: list[str] | None = None
    attributes: dict[str, Any] | None = None
    notes: str | None = None
    is_locked: bool | None = None


class ItemOut(Schema):
    id: UUID
    container_id: UUID | None
    container_name: str | None
    category: str
    status: str
    title: str
    country: str
    year: str
    mint_or_refiner: str
    denomination: str
    series: str
    quantity: int
    metal_type: str
    weight_value: Decimal
    weight_unit: str
    purity: Decimal
    fine_troy_oz: Decimal
    grading_service: str
    cert_number: str
    cert_verification_status: str = ""
    cert_verified_at: datetime | None = None
    cert_verification_source: str = ""
    cert_verification_url: str = ""
    cert_population: int | None = None
    cert_population_higher: int | None = None
    cert_warnings: list[str] = []
    grade: str
    numeric_grade: Decimal | None = None
    photograde_user_grade: str = ""
    strike_designation: str = CollectionItem.StrikeDesignation.NONE
    color_designation: str = CollectionItem.ColorDesignation.NONE
    is_details_grade: bool = False
    details_reason: str = CollectionItem.DetailsReason.NONE
    surface_problems: list[str] = []
    cac_sticker: str = CollectionItem.CacSticker.NONE
    slab_stickers: list[dict[str, Any]] = []
    eye_appeal_tier: str = CollectionItem.EyeAppealTier.UNRATED
    slab_generation: str = ""
    slab_designation: str = ""
    estimated_grade: str
    estimated_grade_range: str
    estimated_grade_rationale: str
    grading_upside_usd: Decimal | None
    ai_confidence: float | None
    ai_enrichment_pending: bool = False
    serial_number: str
    purchase_price: Decimal | None
    purchase_date: date | None
    vendor: str
    sold_price: Decimal | None
    sold_date: date | None
    melt_value_unit: Decimal
    market_value_unit: Decimal
    market_value_low: Decimal | None
    market_value_high: Decimal | None
    total_melt_value: Decimal
    melt_incomplete: bool = False
    total_market_value: Decimal
    buyback_spread_pct: Decimal | None = None
    liquidation_value_unit: Decimal = Decimal("0.00")
    total_liquidation_value: Decimal = Decimal("0.00")
    display_currency: str = "USD"
    collector_premium_total: Decimal
    collector_premium_pct: float | None
    unrealized_gain_loss: Decimal | None
    valuation_source: str
    valuation_confidence: str
    collectibility_tier: str
    hold_outlook: str
    valuation_drivers: list[str]
    is_estimate: bool
    valued_at: datetime | None
    mint_mark: str
    mintage: int | None
    is_key_date: bool = False
    key_date_tier: str = CollectionItem.KeyDateTier.COMMON
    survival_estimate_total: int | None = None
    survival_estimate_ms65: int | None = None
    transition_variant: str = ""
    variety: str
    vam_number: str = ""
    fs_number: str = ""
    breen_number: str = ""
    overton_number: str = ""
    sheldon_number: str = ""
    coneca_number: str = ""
    snow_number: str = ""
    attribution_status: str = CollectionItem.AttributionStatus.UNCHECKED
    error_classification: str = CollectionItem.ErrorClassification.NONE
    pmd_type: str = CollectionItem.PmdType.NONE
    static_ref_key: str = ""
    canonical_issue_id: str = ""
    canonical_type_id: str = ""
    error_type: str = ""
    pick_number: str = ""
    friedberg_number: str = ""
    fancy_serial_tags: list[str] = []
    frb_district: str = ""
    series_year: str = ""
    treasurer_signature: str = ""
    secretary_signature: str = ""
    seal_color: str = ""
    is_star_note: bool = False
    star_note_rarity_tier: str = CollectionItem.StarNoteRarityTier.NONE
    paper_quality_designation: str = CollectionItem.PaperQualityDesignation.NONE
    goldback_state: str = ""
    refiner_id: str = ""
    refiner_accreditation: str = CollectionItem.RefinerAccreditation.NONE
    assay_serial: str = ""
    is_sealed_assay: bool = False
    bar_dimensions_mm: str = ""
    variety_candidates: list[dict[str, Any]] = []
    composition: str
    gross_weight_grams: Decimal | None
    diameter_mm: Decimal | None
    thickness_mm: Decimal | None
    edge_type: str
    designer: str
    catalog_numbers: dict[str, Any]
    specs_provenance: dict[str, str]
    intake_source: str
    photo_verification_status: str
    photo_verification_notes: list[str]
    physically_verified: bool = False
    physical_auth_status: str = CollectionItem.PhysicalAuthStatus.UNVERIFIED
    last_verified_at: datetime | None = None
    measured_weight_g: Decimal | None = None
    measured_diameter_mm: Decimal | None = None
    measured_thickness_mm: Decimal | None = None
    measured_sg: Decimal | None = None
    measured_ping_hz: Decimal | None = None
    magnetic_response: str = CollectionItem.MagneticResponse.UNKNOWN
    weight_tolerance_g: Decimal | None = None
    specific_gravity_target: Decimal | None = None
    ping_frequency_hz_target: Decimal | None = None
    sort_category: str
    sort_subcategory: str
    sort_override: bool
    sort_updated_at: datetime | None
    taxonomy_path: str = ""
    taxonomy_node_id: UUID | None = None
    is_graded: bool
    is_card_item: bool = False
    card_game: str = ""
    set_name: str = ""
    set_code: str = ""
    card_number: str = ""
    rarity: str = ""
    card_finish: str = ""
    card_edition: str = ""
    language: str = ""
    raw_condition: str = ""
    appraisal_job_id: UUID | None = None
    ownership_type: str = CollectionItem.OwnershipType.OWNED
    hold_until: datetime | None = None
    hold_active: bool = False
    want_list_matches: list[dict[str, Any]] = []
    tags: list[str]
    attributes: dict[str, Any]
    notes: str
    is_locked: bool = False
    primary_photo_url: str | None
    primary_thumbnail_url: str | None = None
    primary_variants: dict[str, PhotoVariantOut] = {}
    primary_placeholder: str | None = None
    photos: list[PhotoOut]
    created_at: datetime
    updated_at: datetime


class CsvImportRowError(Schema):
    row: int
    error: str


class CsvImportResult(Schema):
    created_count: int
    errors: list[CsvImportRowError]


class CsvImportPreviewOut(Schema):
    detected_preset: str
    headers: list[str]
    target_fields: list[str]
    suggested_mapping: dict[str, str]
    total_rows: int
    sample_rows: list[dict[str, str]]
    normalized_preview: list[dict[str, Any]]


class MappedCsvImportResult(Schema):
    created_count: int
    queued_appraisals: int = 0
    errors: list[CsvImportRowError]
    warnings: list[str]


class BulkDeleteIn(Schema):
    item_ids: list[UUID]


class BulkDeleteOut(Schema):
    deleted_count: int


class BulkUpdateIn(Schema):
    item_ids: list[UUID]
    category: str | None = None
    status: str | None = None
    container_id: UUID | None = None
    clear_container: bool = False
    metal_type: str | None = None
    grading_service: str | None = None
    clear_slab: bool = False
    hold_override_reason: str | None = None
    add_tags: list[str] | None = None
    remove_tags: list[str] | None = None


class BulkUpdateOut(Schema):
    updated_count: int


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _signed_field_url(field) -> str | None:
    if not field or not getattr(field, "name", ""):
        return None
    return build_signed_media_url(field.name)


def _photo_to_out(photo: ItemPhoto) -> PhotoOut:
    url = _signed_field_url(photo.image) or ""
    thumb_url = _signed_field_url(photo.thumbnail) or (url or None)
    variants_out: dict[str, PhotoVariantOut] = {}
    for tier, meta in (photo.variants or {}).items():
        if isinstance(meta, dict) and meta.get("path"):
            variants_out[str(tier)] = PhotoVariantOut(
                url=build_signed_media_url(meta["path"]),
                width=int(meta.get("width") or 0),
                height=int(meta.get("height") or 0),
                bytes=int(meta.get("bytes") or 0),
            )
    has_rev = bool(
        photo.original_image
        and getattr(photo.original_image, "name", "")
        and (photo.original_expires_at is None or photo.original_expires_at > timezone.now())
    )
    return PhotoOut(
        id=photo.id,
        url=url,
        thumbnail_url=thumb_url,
        variants=variants_out,
        placeholder=photo.placeholder or None,
        label=photo.label,
        is_primary=photo.is_primary,
        sort_order=photo.sort_order,
        width=photo.width,
        height=photo.height,
        verification_status=photo.verification_status,
        verification_notes=photo.verification_notes or [],
        is_locked=bool(photo.is_locked),
        has_reversible_original=has_rev,
        original_expires_at=photo.original_expires_at if has_rev else None,
        cleanup_status=photo.cleanup_status or ItemPhoto.CleanupStatus.PENDING,
        cleaned_at=photo.cleaned_at,
        created_at=photo.created_at,
    )


CARD_ATTRIBUTE_FIELDS = (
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


def _apply_card_fields(
    item: CollectionItem,
    values: dict[str, Any],
    provenance: dict[str, str] | None = None,
) -> None:
    """Sync structured card fields into dedicated indexed columns AND item.attributes."""
    attrs = dict(item.attributes or {})
    col_map = {
        "card_game": "card_game",
        "set_name": "set_name",
        "set_code": "set_code",
        "card_number": "card_number",
        "rarity": "card_rarity",
        "card_finish": "card_finish",
        "card_edition": "card_edition",
        "language": "card_language",
        "raw_condition": "raw_condition",
    }
    for field in CARD_ATTRIBUTE_FIELDS:
        if field not in values:
            continue
        raw_val = values[field]
        cleaned = str(raw_val or "").strip()
        setattr(item, col_map[field], cleaned)
        if cleaned:
            attrs[field] = cleaned
            if provenance is not None:
                provenance[field] = "USER"
        else:
            attrs.pop(field, None)
            if provenance is not None:
                provenance.pop(field, None)
    if attrs.get("set_name") and not item.series:
        item.series = str(attrs["set_name"])
    elif item.series and not attrs.get("set_name") and item.is_card_item:
        attrs["set_name"] = item.series
        item.set_name = item.series
    item.attributes = attrs


def _item_physically_verified(item: CollectionItem) -> bool:
    return item.physical_auth_status == CollectionItem.PhysicalAuthStatus.PASSED


def _item_to_out(
    item: CollectionItem,
    appraisal_job_id: UUID | None = None,
    want_list_matches: list[dict[str, Any]] | None = None,
) -> ItemOut:
    photos = list(item.photos.all())
    photo_outs = [_photo_to_out(p) for p in photos]
    primary_out = next(
        (p_out for p_out in photo_outs if p_out.is_primary),
        photo_outs[0] if photo_outs else None,
    )
    attrs = item.attributes if isinstance(item.attributes, dict) else {}
    is_card = item.is_card_item
    ws_spreads = (
        item.workspace.buyback_spreads
        if CollectionItem.workspace.is_cached(item)
        else None
    )
    liq_unit = liquidation_value_unit(item, ws_spreads)
    set_name = str(attrs.get("set_name") or (item.series if is_card else "") or "")
    return ItemOut(
        id=item.id,
        container_id=item.container_id,
        container_name=item.container.name if item.container else None,
        category=item.category,
        status=item.status,
        title=item.title,
        country=item.country,
        year=item.year,
        mint_or_refiner=item.mint_or_refiner,
        denomination=item.denomination,
        series=item.series,
        quantity=item.quantity,
        metal_type=item.metal_type,
        weight_value=item.weight_value,
        weight_unit=item.weight_unit,
        purity=item.purity,
        fine_troy_oz=item.fine_troy_oz,
        grading_service=item.grading_service,
        cert_number=item.cert_number,
        cert_verification_status=item.cert_verification_status or "",
        cert_verified_at=item.cert_verified_at,
        cert_verification_source=item.cert_verification_source or "",
        cert_verification_url=item.cert_verification_url or "",
        cert_population=(
            item.cert_population
            if item.cert_population is not None
            else (
                int(attrs["population"])
                if attrs.get("population") not in (None, "") and str(attrs.get("population")).isdigit()
                else None
            )
        ),
        cert_population_higher=(
            item.cert_population_higher
            if item.cert_population_higher is not None
            else (
                int(attrs["population_higher"])
                if attrs.get("population_higher") not in (None, "")
                and str(attrs.get("population_higher")).isdigit()
                else None
            )
        ),
        cert_warnings=list(attrs.get("cert_warnings") or []),
        grade=item.grade,
        numeric_grade=item.numeric_grade,
        photograde_user_grade=item.photograde_user_grade,
        strike_designation=item.strike_designation,
        color_designation=item.color_designation,
        is_details_grade=bool(item.is_details_grade),
        details_reason=item.details_reason,
        surface_problems=list(item.surface_problems or []),
        cac_sticker=item.cac_sticker,
        slab_stickers=list(getattr(item, "slab_stickers", None) or []),
        eye_appeal_tier=item.eye_appeal_tier,
        slab_generation=item.slab_generation,
        slab_designation=(
            getattr(item, "slab_designation", "")
            or str((item.attributes or {}).get("slab_designation") or "")
        ),
        estimated_grade=item.estimated_grade,
        estimated_grade_range=item.estimated_grade_range,
        estimated_grade_rationale=item.estimated_grade_rationale,
        grading_upside_usd=item.grading_upside_usd,
        ai_confidence=item.ai_confidence,
        ai_enrichment_pending=item.ai_enrichment_pending,
        serial_number=item.serial_number,
        purchase_price=item.purchase_price,
        purchase_date=item.purchase_date,
        vendor=item.vendor,
        sold_price=item.sold_price,
        sold_date=item.sold_date,
        melt_value_unit=item.melt_value_unit,
        market_value_unit=item.market_value_unit,
        market_value_low=item.market_value_low,
        market_value_high=item.market_value_high,
        total_melt_value=item.total_melt_value,
        melt_incomplete=not item.melt_weight_complete(),
        total_market_value=item.total_market_value,
        buyback_spread_pct=item.buyback_spread_pct,
        liquidation_value_unit=liq_unit,
        total_liquidation_value=quantize_money(liq_unit * item.quantity),
        collector_premium_total=item.collector_premium_total,
        collector_premium_pct=item.collector_premium_pct,
        unrealized_gain_loss=item.unrealized_gain_loss,
        valuation_source=item.valuation_source,
        valuation_confidence=item.valuation_confidence,
        collectibility_tier=item.collectibility_tier,
        hold_outlook=item.hold_outlook,
        valuation_drivers=item.valuation_drivers or [],
        is_estimate=item.is_estimate,
        valued_at=item.valued_at,
        mint_mark=item.mint_mark,
        mintage=item.mintage,
        is_key_date=bool(item.is_key_date),
        key_date_tier=item.key_date_tier,
        survival_estimate_total=item.survival_estimate_total,
        survival_estimate_ms65=item.survival_estimate_ms65,
        transition_variant=item.transition_variant,
        variety=item.variety,
        vam_number=item.vam_number,
        fs_number=item.fs_number,
        breen_number=item.breen_number,
        overton_number=item.overton_number,
        sheldon_number=item.sheldon_number,
        coneca_number=item.coneca_number,
        snow_number=item.snow_number,
        attribution_status=item.attribution_status,
        error_classification=item.error_classification,
        pmd_type=item.pmd_type,
        static_ref_key=item.static_ref_key,
        canonical_issue_id=item.canonical_issue_id,
        canonical_type_id=item.canonical_type_id,
        error_type=item.error_type,
        pick_number=item.pick_number,
        friedberg_number=item.friedberg_number,
        fancy_serial_tags=list(item.fancy_serial_tags or []),
        frb_district=item.frb_district,
        series_year=item.series_year,
        treasurer_signature=item.treasurer_signature,
        secretary_signature=item.secretary_signature,
        seal_color=item.seal_color,
        is_star_note=bool(item.is_star_note),
        star_note_rarity_tier=item.star_note_rarity_tier,
        paper_quality_designation=item.paper_quality_designation,
        goldback_state=item.goldback_state,
        refiner_id=item.refiner_id,
        refiner_accreditation=item.refiner_accreditation,
        assay_serial=item.assay_serial,
        is_sealed_assay=bool(item.is_sealed_assay),
        bar_dimensions_mm=item.bar_dimensions_mm,
        variety_candidates=list(attrs.get("variety_candidates") or []),
        composition=item.composition,
        gross_weight_grams=item.gross_weight_grams,
        diameter_mm=item.diameter_mm,
        thickness_mm=item.thickness_mm,
        edge_type=item.edge_type,
        designer=item.designer,
        catalog_numbers=item.catalog_numbers or {},
        specs_provenance=item.specs_provenance or {},
        intake_source=item.intake_source,
        photo_verification_status=item.photo_verification_status,
        photo_verification_notes=item.photo_verification_notes or [],
        physically_verified=item.physical_auth_status == CollectionItem.PhysicalAuthStatus.PASSED,
        physical_auth_status=item.physical_auth_status,
        last_verified_at=item.last_verified_at,
        measured_weight_g=item.measured_weight_g,
        measured_diameter_mm=item.measured_diameter_mm,
        measured_thickness_mm=item.measured_thickness_mm,
        measured_sg=item.measured_sg,
        measured_ping_hz=item.measured_ping_hz,
        magnetic_response=item.magnetic_response,
        weight_tolerance_g=item.weight_tolerance_g,
        specific_gravity_target=item.specific_gravity_target,
        ping_frequency_hz_target=item.ping_frequency_hz_target,
        sort_category=item.sort_category,
        sort_subcategory=item.sort_subcategory,
        sort_override=item.sort_override,
        sort_updated_at=item.sort_updated_at,
        taxonomy_path=item.taxonomy_path or "",
        taxonomy_node_id=item.taxonomy_node_id,
        is_graded=item.is_graded,
        is_card_item=is_card,
        card_game=item.card_game or str(attrs.get("card_game") or ""),
        set_name=item.set_name or set_name,
        set_code=item.set_code or str(attrs.get("set_code") or ""),
        card_number=item.card_number or str(attrs.get("card_number") or ""),
        rarity=item.card_rarity or str(attrs.get("rarity") or ""),
        card_finish=item.card_finish or str(attrs.get("card_finish") or ""),
        card_edition=item.card_edition or str(attrs.get("card_edition") or ""),
        language=item.card_language or str(attrs.get("language") or ""),
        raw_condition=item.raw_condition or str(attrs.get("raw_condition") or ""),
        appraisal_job_id=appraisal_job_id,
        ownership_type=item.ownership_type,
        hold_until=item.hold_until,
        hold_active=item.hold_active,
        want_list_matches=want_list_matches or [],
        tags=item.tags or [],
        attributes=item.attributes or {},
        notes=item.notes,
        is_locked=bool(item.is_locked),
        primary_photo_url=(primary_out.url or None) if primary_out else None,
        primary_thumbnail_url=primary_out.thumbnail_url if primary_out else None,
        primary_variants=primary_out.variants if primary_out else {},
        primary_placeholder=primary_out.placeholder if primary_out else None,
        photos=photo_outs,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _delete_photo_files(photo: ItemPhoto) -> None:
    """Schedule removal of full-size image and thumbnail derivatives after DB commit."""
    storage = photo.image.storage if photo.image else None
    names = [
        n
        for n in (
            photo.image.name if photo.image else "",
            photo.thumbnail.name if photo.thumbnail else "",
            *variant_storage_names(photo),
        )
        if n
    ]
    if storage and names:
        transaction.on_commit(lambda: [storage.delete(n) for n in names])


def _validate_container(workspace, container_id: UUID | None) -> Container | None:
    if container_id is None:
        return None
    container = Container.objects.filter(id=container_id, workspace=workspace).first()
    if not container:
        raise HttpError(404, "Container not found in active workspace.")
    return container


def _assert_no_container_cycle(container: Container, new_parent: Container | None) -> None:
    """Reject assigning a container's parent to itself or any descendant in a single query."""
    if new_parent is None:
        return
    parent_map = dict(
        Container.objects.filter(workspace=container.workspace).values_list("id", "parent_id")
    )
    seen: set[UUID] = {container.id}
    curr_id: UUID | None = new_parent.id
    while curr_id is not None:
        if curr_id in seen:
            raise HttpError(400, "Circular container hierarchy is not allowed.")
        seen.add(curr_id)
        curr_id = parent_map.get(curr_id)


def _build_container_tree(workspace) -> list[ContainerOut]:
    containers = list(Container.objects.filter(workspace=workspace))
    items = list(
        CollectionItem.objects.filter(
            workspace=workspace,
            container__isnull=False,
        ).exclude(status=CollectionItem.Status.SOLD)
    )

    direct_stats: dict[UUID, dict[str, Any]] = {
        c.id: {"count": 0, "market": Decimal("0.00"), "melt": Decimal("0.00")}
        for c in containers
    }
    for item in items:
        if item.container_id in direct_stats:
            st = direct_stats[item.container_id]
            st["count"] += item.quantity
            st["market"] += item.total_market_value
            st["melt"] += item.vault_melt_value

    children_map: dict[UUID | None, list[Container]] = {}
    for c in containers:
        children_map.setdefault(c.parent_id, []).append(c)

    def build_node(c: Container) -> ContainerOut:
        child_nodes = [build_node(ch) for ch in children_map.get(c.id, [])]
        st = direct_stats[c.id]
        total_count = st["count"] + sum(ch.total_item_count for ch in child_nodes)
        total_market = st["market"] + sum(ch.total_market_value for ch in child_nodes)
        total_melt = st["melt"] + sum(ch.total_melt_value for ch in child_nodes)
        return ContainerOut(
            id=c.id,
            name=c.name,
            container_type=c.container_type,
            parent_id=c.parent_id,
            location_notes=c.location_notes,
            direct_item_count=st["count"],
            total_item_count=total_count,
            total_market_value=total_market.quantize(Decimal("0.01")),
            total_melt_value=total_melt.quantize(Decimal("0.01")),
            children=child_nodes,
        )

    return [build_node(root) for root in children_map.get(None, [])]


def _find_container_node(nodes: list[ContainerOut], target_id: UUID) -> ContainerOut | None:
    for node in nodes:
        if node.id == target_id:
            return node
        match = _find_container_node(node.children, target_id)
        if match is not None:
            return match
    return None


# ---------------------------------------------------------------------------
# Containers
# ---------------------------------------------------------------------------


@catalog_router.get("/containers", response=list[ContainerOut])
def list_containers(request):
    return _build_container_tree(request.workspace)


@catalog_router.post("/containers", response={201: ContainerOut})
def create_container(request, payload: ContainerIn):
    require_editor(request)
    parent = _validate_container(request.workspace, payload.parent_id)
    container = Container.objects.create(
        workspace=request.workspace,
        parent=parent,
        name=payload.name.strip(),
        container_type=payload.container_type,
        location_notes=payload.location_notes,
    )
    return Status(
        201,
        ContainerOut(
            id=container.id,
            name=container.name,
            container_type=container.container_type,
            parent_id=container.parent_id,
            location_notes=container.location_notes,
            direct_item_count=0,
            total_item_count=0,
            total_market_value=Decimal("0.00"),
            total_melt_value=Decimal("0.00"),
            children=[],
        ),
    )


@catalog_router.patch("/containers/{container_id}", response=ContainerOut)
def update_container(request, container_id: UUID, payload: ContainerIn):
    require_editor(request)
    container = get_object_or_404(Container, id=container_id, workspace=request.workspace)
    parent = _validate_container(request.workspace, payload.parent_id)
    _assert_no_container_cycle(container, parent)
    container.name = payload.name.strip()
    container.container_type = payload.container_type
    container.parent = parent
    container.location_notes = payload.location_notes
    container.save()
    tree = _build_container_tree(request.workspace)
    node = _find_container_node(tree, container.id)
    if node is not None:
        return node
    return ContainerOut(
        id=container.id,
        name=container.name,
        container_type=container.container_type,
        parent_id=container.parent_id,
        location_notes=container.location_notes,
        direct_item_count=0,
        total_item_count=0,
        total_market_value=Decimal("0.00"),
        total_melt_value=Decimal("0.00"),
        children=[],
    )


@catalog_router.delete("/containers/{container_id}", response={204: None})
def delete_container(request, container_id: UUID):
    require_editor(request)
    container = get_object_or_404(Container, id=container_id, workspace=request.workspace)
    container.delete()
    return Status(204, None)


# ---------------------------------------------------------------------------
# Presets & Items
# ---------------------------------------------------------------------------


@catalog_router.get("/items/presets")
def get_item_presets(request):
    return ITEM_PRESETS


@catalog_router.post("/items/samples", response={201: dict})
def create_sample_items(request):
    require_editor(request)
    from .samples import insert_sample_items

    created = insert_sample_items(request.workspace)
    return Status(
        201,
        {
            "created_count": len(created),
            "item_ids": [str(item.id) for item in created],
        },
    )


@catalog_router.delete("/items/samples")
def remove_sample_items(request):
    require_editor(request)
    from .samples import delete_sample_items

    deleted_count = delete_sample_items(request.workspace)
    return {"deleted_count": deleted_count}


class TaxonomyNodeOut(Schema):
    id: str
    name: str
    slug: str
    kind: str
    path: str
    child_count: int
    children: list["TaxonomyNodeOut"] = []


@catalog_router.get("/taxonomy/tree")
def get_taxonomy_tree(request):
    if TaxonomyNode.objects.filter(kind=TaxonomyNode.Kind.MAIN).count() < 5:
        seed_taxonomy()
    return serialize_tree()


@catalog_router.post("/taxonomy/seed")
def post_taxonomy_seed(request):
    if not (request.user.is_staff or request.user.is_superuser):
        raise HttpError(403, "Global Admin access required to seed global taxonomy.")
    n = seed_taxonomy(force=True)
    return {"seeded": n, "total": TaxonomyNode.objects.count(), "tree": serialize_tree()}


class ItemPageOut(Schema):
    items: list[ItemOut]
    total_count: int
    limit: int
    offset: int
    next_offset: int | None = None
    has_more: bool


@catalog_router.get("/items", response=list[ItemOut] | ItemPageOut)
def list_items(
    request,
    category: str | None = None,
    sort_category: str | None = None,
    sort_subcategory: str | None = None,
    taxonomy_path: str | None = None,
    graded: bool | None = None,
    metal_type: str | None = None,
    container_id: UUID | None = None,
    grading_service: str | None = None,
    status: str | None = None,
    ownership_type: str | None = None,
    static_ref_key: str | None = None,
    fs_number: str | None = None,
    vam_number: str | None = None,
    overton_number: str | None = None,
    sheldon_number: str | None = None,
    coneca_number: str | None = None,
    breen_number: str | None = None,
    snow_number: str | None = None,
    error_classification: str | None = None,
    attribution_status: str | None = None,
    pmd_type: str | None = None,
    has_attribution: bool | None = None,
    physical_auth_status: str | None = None,
    magnetic_response: str | None = None,
    strike_designation: str | None = None,
    color_designation: str | None = None,
    is_details_grade: bool | None = None,
    details_reason: str | None = None,
    cac_sticker: str | None = None,
    eye_appeal_tier: str | None = None,
    slab_generation: str | None = None,
    min_numeric_grade: Decimal | None = None,
    max_numeric_grade: Decimal | None = None,
    key_date_tier: str | None = None,
    is_key_date: bool | None = None,
    transition_variant: str | None = None,
    card_game: str | None = None,
    set_code: str | None = None,
    card_number: str | None = None,
    card_rarity: str | None = None,
    frb_district: str | None = None,
    is_star_note: bool | None = None,
    star_note_rarity_tier: str | None = None,
    paper_quality_designation: str | None = None,
    goldback_state: str | None = None,
    refiner_id: str | None = None,
    refiner_accreditation: str | None = None,
    is_sealed_assay: bool | None = None,
    tag: str | None = None,
    is_estimate: bool | None = None,
    q: str | None = None,
    sort: str = "-created_at",
    limit: int = Query(200, ge=1, le=200),
    offset: int = Query(0, ge=0),
    paginated: bool = False,
):
    from apps.catalog.attribution import safe_normalize_filter_code

    qs = (
        CollectionItem.objects.filter(workspace=request.workspace)
        .select_related("container", "taxonomy_node", "workspace")
        .prefetch_related("photos")
    )

    if category:
        qs = qs.filter(category=category)
    if sort_category:
        qs = qs.filter(sort_category=sort_category)
    if sort_subcategory:
        qs = qs.filter(sort_subcategory=sort_subcategory)
    if taxonomy_path:
        prefix = taxonomy_path.strip().rstrip("/")
        qs = qs.filter(Q(taxonomy_path=prefix) | Q(taxonomy_path__startswith=prefix + "/"))
    if graded is True:
        qs = qs.filter(category=CollectionItem.Category.SLAB)
    elif graded is False:
        qs = qs.exclude(category=CollectionItem.Category.SLAB)
    if metal_type:
        qs = qs.filter(metal_type=metal_type)
    if container_id:
        qs = qs.filter(container_id=container_id)
    if grading_service:
        qs = qs.filter(grading_service=grading_service)
    if status:
        qs = qs.filter(status=status)
    if ownership_type:
        qs = qs.filter(ownership_type=ownership_type)
    if static_ref_key:
        qs = qs.filter(static_ref_key=static_ref_key.strip())
    for field_name, raw_val in (
        ("fs_number", fs_number),
        ("vam_number", vam_number),
        ("overton_number", overton_number),
        ("sheldon_number", sheldon_number),
        ("coneca_number", coneca_number),
        ("breen_number", breen_number),
        ("snow_number", snow_number),
    ):
        if raw_val and raw_val.strip():
            norm = safe_normalize_filter_code(field_name, raw_val)
            qs = qs.filter(**{f"{field_name}__startswith": norm})
    if error_classification:
        qs = qs.filter(error_classification=error_classification.strip().upper())
    if attribution_status:
        qs = qs.filter(attribution_status=attribution_status.strip().upper())
    if pmd_type:
        qs = qs.filter(pmd_type=pmd_type.strip().upper())
    if physical_auth_status:
        qs = qs.filter(physical_auth_status=physical_auth_status.strip().upper())
    if magnetic_response:
        qs = qs.filter(magnetic_response=magnetic_response.strip().upper())
    if strike_designation:
        qs = qs.filter(strike_designation=strike_designation.strip().upper())
    if color_designation:
        qs = qs.filter(color_designation=color_designation.strip().upper())
    if is_details_grade is not None:
        qs = qs.filter(is_details_grade=is_details_grade)
    if details_reason:
        qs = qs.filter(details_reason=details_reason.strip().upper())
    if cac_sticker:
        qs = qs.filter(cac_sticker=cac_sticker.strip().upper())
    if eye_appeal_tier:
        qs = qs.filter(eye_appeal_tier=eye_appeal_tier.strip().upper())
    if slab_generation:
        qs = qs.filter(slab_generation=slab_generation.strip().upper())
    if min_numeric_grade is not None:
        qs = qs.filter(numeric_grade__gte=min_numeric_grade)
    if max_numeric_grade is not None:
        qs = qs.filter(numeric_grade__lte=max_numeric_grade)
    if key_date_tier:
        qs = qs.filter(key_date_tier=key_date_tier.strip().upper())
    if is_key_date is not None:
        qs = qs.filter(is_key_date=is_key_date)
    if transition_variant:
        qs = qs.filter(transition_variant=transition_variant.strip().upper())
    if card_game:
        qs = qs.filter(card_game__iexact=card_game.strip())
    if set_code:
        qs = qs.filter(set_code__iexact=set_code.strip())
    if card_number:
        qs = qs.filter(card_number__iexact=card_number.strip())
    if card_rarity:
        qs = qs.filter(card_rarity__iexact=card_rarity.strip())
    if frb_district:
        qs = qs.filter(frb_district__iexact=frb_district.strip())
    if is_star_note is not None:
        qs = qs.filter(is_star_note=is_star_note)
    if star_note_rarity_tier:
        qs = qs.filter(star_note_rarity_tier=star_note_rarity_tier.strip().upper())
    if paper_quality_designation:
        qs = qs.filter(paper_quality_designation=paper_quality_designation.strip().upper())
    if goldback_state:
        qs = qs.filter(goldback_state__iexact=goldback_state.strip())
    if refiner_id:
        qs = qs.filter(refiner_id__iexact=refiner_id.strip())
    if refiner_accreditation:
        qs = qs.filter(refiner_accreditation=refiner_accreditation.strip().upper())
    if is_sealed_assay is not None:
        qs = qs.filter(is_sealed_assay=is_sealed_assay)
    if has_attribution is not None:
        attr_q = (
            ~Q(fs_number="")
            | ~Q(vam_number="")
            | ~Q(overton_number="")
            | ~Q(sheldon_number="")
            | ~Q(coneca_number="")
            | ~Q(breen_number="")
            | ~Q(snow_number="")
            | Q(attribution_status=CollectionItem.AttributionStatus.CONFIRMED)
            | ~Q(error_classification__in=["", CollectionItem.ErrorClassification.NONE])
        )
        qs = qs.filter(attr_q) if has_attribution else qs.exclude(attr_q)
    if is_estimate is not None:
        qs = qs.filter(is_estimate=is_estimate)
    if q:
        term = q.strip()
        q_filter = (
            Q(title__icontains=term)
            | Q(cert_number__icontains=term)
            | Q(serial_number__icontains=term)
            | Q(mint_or_refiner__icontains=term)
            | Q(country__icontains=term)
            | Q(series__icontains=term)
            | Q(variety__icontains=term)
            | Q(error_type__icontains=term)
            | Q(fs_number__icontains=term)
            | Q(vam_number__icontains=term)
            | Q(overton_number__icontains=term)
            | Q(sheldon_number__icontains=term)
            | Q(coneca_number__icontains=term)
            | Q(breen_number__icontains=term)
            | Q(snow_number__icontains=term)
            | Q(notes__icontains=term)
            | Q(attributes__icontains=term)
        )
        hyphen_term = term.replace(" ", "-")
        if hyphen_term != term:
            q_filter |= (
                Q(fs_number__icontains=hyphen_term)
                | Q(vam_number__icontains=hyphen_term)
                | Q(overton_number__icontains=hyphen_term)
                | Q(sheldon_number__icontains=hyphen_term)
                | Q(coneca_number__icontains=hyphen_term)
                | Q(breen_number__icontains=hyphen_term)
                | Q(snow_number__icontains=hyphen_term)
            )
        qs = qs.filter(q_filter)

    sql_order_map = {
        "-created_at": ("-created_at", "-id"),
        "created_at": ("created_at", "id"),
        "title": ("title", "id"),
        "-purchase_date": ("-purchase_date", "-created_at", "-id"),
        "fs_number": ("fs_number", "id"),
        "-fs_number": ("-fs_number", "-id"),
        "vam_number": ("vam_number", "id"),
        "-vam_number": ("-vam_number", "-id"),
        "overton_number": ("overton_number", "id"),
        "-overton_number": ("-overton_number", "-id"),
        "sheldon_number": ("sheldon_number", "id"),
        "-sheldon_number": ("-sheldon_number", "-id"),
        "coneca_number": ("coneca_number", "id"),
        "-coneca_number": ("-coneca_number", "-id"),
        "attribution_status": ("attribution_status", "id"),
        "-attribution_status": ("-attribution_status", "-id"),
        "error_classification": ("error_classification", "id"),
        "-error_classification": ("-error_classification", "-id"),
        "physical_auth_status": ("physical_auth_status", "id"),
        "-physical_auth_status": ("-physical_auth_status", "-id"),
        "last_verified_at": ("last_verified_at", "id"),
        "-last_verified_at": ("-last_verified_at", "-id"),
        "numeric_grade": (F("numeric_grade").asc(nulls_last=True), "id"),
        "-numeric_grade": (F("numeric_grade").desc(nulls_last=True), "-id"),
        "mintage": (F("mintage").asc(nulls_last=True), "id"),
        "-mintage": (F("mintage").desc(nulls_last=True), "-id"),
        "survival_estimate_ms65": (F("survival_estimate_ms65").asc(nulls_last=True), "id"),
        "-survival_estimate_ms65": (F("survival_estimate_ms65").desc(nulls_last=True), "-id"),
        "key_date_tier": ("key_date_tier", "id"),
        "-key_date_tier": ("-key_date_tier", "-id"),
    }

    if not tag and sort in sql_order_map:
        ordered_qs = qs.order_by(*sql_order_map[sort])
        total_count = ordered_qs.count() if paginated else 0
        page_items = [_item_to_out(i) for i in ordered_qs[offset : offset + limit]]
        if paginated:
            next_offset = offset + limit if offset + limit < total_count else None
            return ItemPageOut(
                items=page_items,
                total_count=total_count,
                limit=limit,
                offset=offset,
                next_offset=next_offset,
                has_more=next_offset is not None,
            )
        return page_items

    items = list(qs)
    if tag:
        items = [i for i in items if tag in (i.tags or [])]

    sort_key_map = {
        "-market_value_total": lambda i: i.total_market_value,
        "market_value_total": lambda i: i.total_market_value,
        "-melt_value_total": lambda i: i.total_melt_value,
        "melt_value_total": lambda i: i.total_melt_value,
        "-gain_loss": lambda i: i.unrealized_gain_loss or Decimal("-999999999"),
        "title": lambda i: i.title.lower(),
        "-purchase_date": lambda i: i.purchase_date or date.min,
        "-created_at": lambda i: i.created_at,
        "created_at": lambda i: i.created_at,
        "fs_number": lambda i: i.fs_number,
        "-fs_number": lambda i: i.fs_number,
        "vam_number": lambda i: i.vam_number,
        "-vam_number": lambda i: i.vam_number,
        "overton_number": lambda i: i.overton_number,
        "-overton_number": lambda i: i.overton_number,
        "sheldon_number": lambda i: i.sheldon_number,
        "-sheldon_number": lambda i: i.sheldon_number,
        "coneca_number": lambda i: i.coneca_number,
        "-coneca_number": lambda i: i.coneca_number,
        "attribution_status": lambda i: i.attribution_status,
        "-attribution_status": lambda i: i.attribution_status,
        "error_classification": lambda i: i.error_classification,
        "-error_classification": lambda i: i.error_classification,
        "physical_auth_status": lambda i: i.physical_auth_status,
        "-physical_auth_status": lambda i: i.physical_auth_status,
        "last_verified_at": lambda i: i.last_verified_at.isoformat() if i.last_verified_at else "",
        "-last_verified_at": lambda i: i.last_verified_at.isoformat() if i.last_verified_at else "",
        "numeric_grade": lambda i: (i.numeric_grade is None, i.numeric_grade if i.numeric_grade is not None else Decimal("0")),
        "-numeric_grade": lambda i: (i.numeric_grade is not None, i.numeric_grade if i.numeric_grade is not None else Decimal("0")),
    }
    reverse = sort.startswith("-")
    key_fn = sort_key_map.get(sort, sort_key_map["-created_at"])
    items.sort(key=key_fn, reverse=reverse)

    total_count = len(items)
    page_items = [_item_to_out(i) for i in items[offset : offset + limit]]
    if paginated:
        next_offset = offset + limit if offset + limit < total_count else None
        return ItemPageOut(
            items=page_items,
            total_count=total_count,
            limit=limit,
            offset=offset,
            next_offset=next_offset,
            has_more=next_offset is not None,
        )
    return page_items


def find_duplicate_item(
    workspace,
    *,
    cert_number: str = "",
    serial_number: str = "",
    assay_serial: str = "",
    category: str | None = None,
    title: str | None = None,
    exclude_item_id: UUID | None = None,
) -> dict[str, str] | None:
    """Return canonical duplicate match dict across cert_number, serial_number, and assay_serial."""
    from apps.catalog.serial_rules import normalize_serial_for_compare

    cleaned_cert = (cert_number or "").strip()
    if cleaned_cert:
        cert_qs = CollectionItem.objects.filter(workspace=workspace, cert_number__iexact=cleaned_cert)
        if exclude_item_id is not None:
            cert_qs = cert_qs.exclude(id=exclude_item_id)
        existing = cert_qs.only("id", "title", "cert_number").first()
        if existing is not None:
            return {
                "id": str(existing.id),
                "title": existing.title,
                "matched_field": "cert_number",
                "matched_value": cleaned_cert,
            }

    effective_serial = (serial_number or "").strip() or (assay_serial or "").strip()
    target_norm = normalize_serial_for_compare(effective_serial)
    if target_norm:
        qs = CollectionItem.objects.filter(workspace=workspace).exclude(
            Q(serial_number="") & Q(assay_serial="")
        )
        if exclude_item_id is not None:
            qs = qs.exclude(id=exclude_item_id)
        if (category or "").upper() == CollectionItem.Category.CARD:
            qs = qs.filter(category=CollectionItem.Category.CARD, title__iexact=(title or "").strip())
        else:
            qs = qs.exclude(category=CollectionItem.Category.CARD)
        for row in qs.only("id", "title", "serial_number", "assay_serial"):
            if (
                normalize_serial_for_compare(row.serial_number) == target_norm
                or normalize_serial_for_compare(row.assay_serial) == target_norm
            ):
                return {
                    "id": str(row.id),
                    "title": row.title,
                    "matched_field": "serial_number",
                    "matched_value": effective_serial,
                }
    return None


def _check_duplicate_cert_number(
    workspace, cert_number: str, exclude_item_id: UUID | None = None
) -> None:
    match = find_duplicate_item(
        workspace,
        cert_number=cert_number,
        exclude_item_id=exclude_item_id,
    )
    if match is not None and match["matched_field"] == "cert_number":
        raise HttpError(
            409,
            f"A slab with cert/barcode '{match['matched_value']}' already exists in this workspace ({match['title']}).",
        )


def _check_duplicate_serial_number(
    workspace,
    serial_number: str,
    category: str | None = None,
    title: str | None = None,
    exclude_item_id: UUID | None = None,
) -> None:
    match = find_duplicate_item(
        workspace,
        serial_number=serial_number,
        category=category,
        title=title,
        exclude_item_id=exclude_item_id,
    )
    if match is not None and match["matched_field"] == "serial_number":
        raise HttpError(
            409,
            f"An item with serial number '{match['matched_value']}' already exists in this workspace ({match['title']}).",
        )


class CheckDuplicateIn(Schema):
    cert_number: str = ""
    serial_number: str = ""
    assay_serial: str = ""
    category: str = ""
    title: str = ""
    exclude_item_id: UUID | None = None


class CheckDuplicateOut(Schema):
    duplicate: bool
    match: dict[str, str] | None = None


_EDITABLE_ITEM_FIELDS = {
    "category",
    "status",
    "title",
    "country",
    "year",
    "mint_or_refiner",
    "denomination",
    "series",
    "quantity",
    "metal_type",
    "weight_value",
    "weight_unit",
    "purity",
    "grading_service",
    "cert_number",
    "grade",
    "numeric_grade",
    "photograde_user_grade",
    "strike_designation",
    "color_designation",
    "is_details_grade",
    "details_reason",
    "surface_problems",
    "cac_sticker",
    "slab_stickers",
    "eye_appeal_tier",
    "slab_generation",
    "slab_designation",
    "estimated_grade",
    "estimated_grade_range",
    "estimated_grade_rationale",
    "grading_upside_usd",
    "serial_number",
    "purchase_price",
    "purchase_date",
    "vendor",
    "sold_price",
    "sold_date",
    "market_value_unit",
    "buyback_spread_pct",
    "mint_mark",
    "mintage",
    "is_key_date",
    "key_date_tier",
    "survival_estimate_total",
    "survival_estimate_ms65",
    "cert_population",
    "cert_population_higher",
    "transition_variant",
    "variety",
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
    "fancy_serial_tags",
    "frb_district",
    "series_year",
    "treasurer_signature",
    "secretary_signature",
    "seal_color",
    "is_star_note",
    "star_note_rarity_tier",
    "paper_quality_designation",
    "goldback_state",
    "refiner_id",
    "refiner_accreditation",
    "assay_serial",
    "is_sealed_assay",
    "bar_dimensions_mm",
    "composition",
    "gross_weight_grams",
    "diameter_mm",
    "thickness_mm",
    "edge_type",
    "designer",
    "catalog_numbers",
    "sort_category",
    "sort_subcategory",
    "sort_override",
    "tags",
    "attributes",
    "notes",
    "is_locked",
}


def _apply_grading_modifier_rules(
    item: CollectionItem,
    *,
    explicit_numeric_grade: Decimal | None = None,
    has_explicit_numeric: bool = False,
) -> None:
    """Validate series eligibility, sync Details flags/problems, and derive numeric_grade."""
    from apps.catalog.reference_data.grading import (
        extract_grade_modifiers,
        parse_numeric_grade,
        validate_designation_for_series,
    )

    try:
        validate_designation_for_series(
            series=item.series or "",
            strike_designation=item.strike_designation or "NONE",
            color_designation=item.color_designation or "NONE",
            grade=item.grade or item.photograde_user_grade or item.estimated_grade or "",
            category=item.category or "COIN",
            title=item.title or "",
        )
    except ValueError as exc:
        raise HttpError(400, str(exc)) from exc

    problems = list(item.surface_problems or [])
    if item.details_reason and item.details_reason != CollectionItem.DetailsReason.NONE:
        item.is_details_grade = True
        if item.details_reason not in problems:
            problems.insert(0, item.details_reason)
    elif problems:
        item.is_details_grade = True
        item.details_reason = problems[0]
    item.surface_problems = problems

    attrs = item.attributes if isinstance(item.attributes, dict) else {}
    slab_desig = str(attrs.get("slab_designation") or "")
    primary_grade = (
        (item.grade or "").strip()
        or (item.photograde_user_grade or "").strip()
        or (item.estimated_grade or "").strip()
    )
    if primary_grade or slab_desig:
        parsed = extract_grade_modifiers(primary_grade, slab_desig, category=item.category or "COIN")
        if parsed["is_details_grade"] and not item.is_details_grade:
            item.is_details_grade = True
        if item.details_reason == CollectionItem.DetailsReason.NONE and parsed["details_reason"] != "NONE":
            item.details_reason = parsed["details_reason"]
        if not item.surface_problems and parsed["surface_problems"]:
            item.surface_problems = parsed["surface_problems"]
        if not item.slab_generation and parsed["slab_generation"]:
            item.slab_generation = parsed["slab_generation"]

    if has_explicit_numeric:
        item.numeric_grade = explicit_numeric_grade
    elif item.is_details_grade and not (
        (item.grade or "").strip() and parse_numeric_grade(item.grade, category=item.category or "COIN") is not None
    ):
        item.numeric_grade = None
    else:
        item.numeric_grade = parse_numeric_grade(primary_grade, category=item.category or "COIN")


def _validate_item_choices_and_bounds(data: dict[str, Any]) -> None:
    from apps.catalog.attribution import ATTRIBUTION_CODE_FIELDS, normalize_attribution_code

    # Coerce Vision/"none" weight units and metal aliases before the choice gate.
    if "weight_unit" in data and data["weight_unit"] is not None:
        data["weight_unit"] = normalize_weight_unit(str(data["weight_unit"]))
    if "metal_type" in data and data["metal_type"] is not None:
        from apps.catalog.importer import normalize_metal_type

        data["metal_type"] = normalize_metal_type(str(data["metal_type"]))
    choice_map = {
        "category": set(CollectionItem.Category.values),
        "status": set(CollectionItem.Status.values),
        "metal_type": set(CollectionItem.MetalType.values),
        "weight_unit": set(CollectionItem.WeightUnit.values),
        "grading_service": set(CollectionItem.GradingService.values),
        "intake_source": set(CollectionItem.IntakeSource.values),
    }
    for field, allowed in choice_map.items():
        if field in data and data[field] is not None and data[field] not in allowed:
            raise HttpError(400, f"Invalid {field}: {data[field]}")
    strict_enum_map = {
        "attribution_status": set(CollectionItem.AttributionStatus.values),
        "error_classification": set(CollectionItem.ErrorClassification.values),
        "pmd_type": set(CollectionItem.PmdType.values),
        "strike_designation": set(CollectionItem.StrikeDesignation.values),
        "color_designation": set(CollectionItem.ColorDesignation.values),
        "details_reason": set(CollectionItem.DetailsReason.values),
        "cac_sticker": set(CollectionItem.CacSticker.values),
        "eye_appeal_tier": set(CollectionItem.EyeAppealTier.values),
        "key_date_tier": set(CollectionItem.KeyDateTier.values),
        "star_note_rarity_tier": set(CollectionItem.StarNoteRarityTier.values),
        "paper_quality_designation": set(CollectionItem.PaperQualityDesignation.values),
        "refiner_accreditation": set(CollectionItem.RefinerAccreditation.values),
    }
    for field, allowed in strict_enum_map.items():
        if field in data and data[field] is not None:
            normalized_enum = str(data[field]).strip().upper()
            if normalized_enum not in allowed:
                raise HttpError(422, f"Invalid {field}: {data[field]}")
            data[field] = normalized_enum
    if "surface_problems" in data and data["surface_problems"] is not None:
        valid_problems = set(CollectionItem.DetailsReason.values) - {"NONE"}
        cleaned_problems: list[str] = []
        for raw_p in data["surface_problems"]:
            code = str(raw_p or "").strip().upper()
            if not code:
                continue
            if code not in valid_problems:
                raise HttpError(422, f"Invalid surface_problems entry: {raw_p}")
            if code not in cleaned_problems:
                cleaned_problems.append(code)
        data["surface_problems"] = cleaned_problems
    if "slab_stickers" in data or "cac_sticker" in data:
        from apps.catalog.reference_data.slab_stickers import normalize_slab_stickers

        norm_stickers, sync_cac = normalize_slab_stickers(
            data.get("slab_stickers"),
            cac_sticker=data.get("cac_sticker"),
        )
        if "slab_stickers" in data and data["slab_stickers"] is not None:
            data["slab_stickers"] = norm_stickers
        if sync_cac != "NONE" and not data.get("cac_sticker"):
            data["cac_sticker"] = sync_cac
        elif data.get("cac_sticker") in {"GREEN", "GOLD"} and "slab_stickers" not in data:
            data["slab_stickers"] = norm_stickers
    for field in ATTRIBUTION_CODE_FIELDS:
        if field in data and data[field] is not None:
            try:
                data[field] = normalize_attribution_code(field, data[field])
            except ValueError as exc:
                raise HttpError(422, str(exc)) from exc
    if "weight_value" in data and data["weight_value"] is not None and data["weight_value"] < 0:
        raise HttpError(400, "weight_value must be >= 0")
    if "purity" in data and data["purity"] is not None and not (Decimal("0") <= data["purity"] <= Decimal("1")):
        raise HttpError(400, "purity must be between 0 and 1")
    if "market_value_unit" in data and data["market_value_unit"] is not None and data["market_value_unit"] < 0:
        raise HttpError(400, "market_value_unit must be >= 0")
    spread = data.get("buyback_spread_pct")
    if spread is not None and not (Decimal("-100") <= spread <= Decimal("100")):
        raise HttpError(400, "buyback_spread_pct must be between -100 and 100")


@catalog_router.post("/items", response={201: ItemOut})
@transaction.atomic
def create_item(request, payload: ItemIn):
    require_editor(request)
    data = payload.dict()
    _validate_item_choices_and_bounds(data)
    if payload.status != CollectionItem.Status.SOLD:
        assert_can_add_active_items(request.workspace.owner, adding=1)
    from apps.catalog.serial_rules import (
        GEIGER_SERIAL_REQUIRED_ERROR,
        is_geiger_silver_bar,
    )

    container = _validate_container(request.workspace, payload.container_id)
    effective_serial = (payload.serial_number or "").strip() or (payload.assay_serial or "").strip()
    if (
        payload.intake_source
        in (CollectionItem.IntakeSource.CAMERA, CollectionItem.IntakeSource.UPLOAD)
        and is_geiger_silver_bar(
            title=payload.title,
            mint_or_refiner=payload.mint_or_refiner,
            series=payload.series,
            metal_type=payload.metal_type,
            category=(
            CollectionItem.Category.COIN
            if payload.category == CollectionItem.Category.FLIPPER
            else payload.category
        ),
        )
        and not effective_serial
    ):
        raise HttpError(400, GEIGER_SERIAL_REQUIRED_ERROR)
    resolved_category = (
        CollectionItem.Category.COIN
        if payload.category == CollectionItem.Category.FLIPPER
        else payload.category
    )
    is_slab_category = resolved_category == CollectionItem.Category.SLAB
    effective_grading_service = (
        payload.grading_service if is_slab_category else CollectionItem.GradingService.NONE
    )
    effective_cert_number = payload.cert_number.strip() if is_slab_category else ""
    effective_grade = payload.grade.strip() if is_slab_category else ""
    if is_slab_category:
        _check_duplicate_cert_number(request.workspace, effective_cert_number)
    _check_duplicate_serial_number(
        request.workspace,
        effective_serial,
        category=resolved_category,
        title=payload.title,
    )
    item = CollectionItem(
        workspace=request.workspace,
        container=container,
        category=resolved_category,
        status=payload.status,
        title=payload.title.strip(),
        country=payload.country,
        year=payload.year,
        mint_or_refiner=payload.mint_or_refiner,
        denomination=payload.denomination,
        series=payload.series,
        quantity=max(1, payload.quantity),
        metal_type=payload.metal_type,
        weight_value=payload.weight_value,
        weight_unit=data["weight_unit"],
        purity=payload.purity,
        grading_service=effective_grading_service,
        cert_number=effective_cert_number,
        cert_verification_status=(
            payload.cert_verification_status.strip().upper()
            if is_slab_category
            and payload.cert_verification_status.strip().upper()
            in dict(CollectionItem.CertVerificationStatus.choices)
            else ""
        ),
        cert_verified_at=(
            (
                payload.cert_verified_at
                or (
                    timezone.now()
                    if payload.cert_verification_status.strip().upper()
                    in {"VERIFIED", "MISMATCH", "NOT_FOUND"}
                    else None
                )
            )
            if is_slab_category
            else None
        ),
        cert_verification_source=payload.cert_verification_source.strip()[:64] if is_slab_category else "",
        cert_verification_url=payload.cert_verification_url.strip()[:512] if is_slab_category else "",
        grade=effective_grade,
        numeric_grade=data.get("numeric_grade"),
        photograde_user_grade=(payload.photograde_user_grade or "").strip(),
        strike_designation=data.get("strike_designation") or CollectionItem.StrikeDesignation.NONE,
        color_designation=data.get("color_designation") or CollectionItem.ColorDesignation.NONE,
        is_details_grade=bool(data.get("is_details_grade", False)),
        details_reason=data.get("details_reason") or CollectionItem.DetailsReason.NONE,
        surface_problems=list(data.get("surface_problems") or []),
        cac_sticker=data.get("cac_sticker") or CollectionItem.CacSticker.NONE,
        slab_stickers=list(data.get("slab_stickers") or []),
        eye_appeal_tier=data.get("eye_appeal_tier") or CollectionItem.EyeAppealTier.UNRATED,
        slab_generation=(payload.slab_generation or "").strip().upper(),
        slab_designation=(
            (payload.slab_designation or "").strip()
            or str((payload.attributes or {}).get("slab_designation") or "").strip()
        )[:120],
        estimated_grade=payload.estimated_grade.strip(),
        ai_confidence=None,
        ai_enrichment_pending=False,
        ai_enqueued_at=None,
        serial_number=effective_serial,
        purchase_price=payload.purchase_price,
        purchase_date=payload.purchase_date,
        vendor=payload.vendor,
        sold_price=payload.sold_price,
        sold_date=payload.sold_date,
        market_value_unit=payload.market_value_unit,
        buyback_spread_pct=payload.buyback_spread_pct,
        valuation_source=CollectionItem.ValuationSource.MANUAL,
        is_estimate=False,
        valued_at=timezone.now() if payload.market_value_unit > 0 else None,
        tags=payload.tags,
        attributes=payload.attributes,
        notes=payload.notes,
    )
    # Compute live melt value if a spot snapshot exists
    from apps.valuation.services import (
        _clean_item_title,
        refresh_item_melt_from_latest_spot,
        start_appraisal_job,
    )

    raw_title = payload.title.strip()
    if payload.intake_source in {
        CollectionItem.IntakeSource.CAMERA,
        CollectionItem.IntakeSource.UPLOAD,
        CollectionItem.IntakeSource.CSV,
    }:
        cleaned = _clean_item_title(raw_title)
        if cleaned:
            item.title = cleaned

    item.intake_source = payload.intake_source
    item.photo_verification_status = payload.photo_verification_status
    item.photo_verification_notes = payload.photo_verification_notes
    item.mint_mark = payload.mint_mark
    item.mintage = payload.mintage
    item.is_key_date = bool(payload.is_key_date)
    item.key_date_tier = data.get("key_date_tier") or CollectionItem.KeyDateTier.COMMON
    item.survival_estimate_total = payload.survival_estimate_total
    item.survival_estimate_ms65 = payload.survival_estimate_ms65
    item.cert_population = payload.cert_population
    item.cert_population_higher = payload.cert_population_higher
    item.transition_variant = (payload.transition_variant or "").strip().upper()
    item.variety = payload.variety
    item.vam_number = data["vam_number"]
    item.fs_number = data["fs_number"]
    item.breen_number = data["breen_number"]
    item.overton_number = data["overton_number"]
    item.sheldon_number = data["sheldon_number"]
    item.coneca_number = data["coneca_number"]
    item.snow_number = data["snow_number"]
    item.attribution_status = data["attribution_status"]
    item.error_classification = data["error_classification"]
    item.pmd_type = data["pmd_type"]
    item.static_ref_key = payload.static_ref_key
    item.error_type = payload.error_type
    item.pick_number = payload.pick_number
    item.friedberg_number = payload.friedberg_number
    item.fancy_serial_tags = list(payload.fancy_serial_tags or [])
    item.frb_district = (payload.frb_district or "").strip().upper()
    item.series_year = (payload.series_year or "").strip().upper()
    item.treasurer_signature = (payload.treasurer_signature or "").strip()
    item.secretary_signature = (payload.secretary_signature or "").strip()
    item.seal_color = (payload.seal_color or "").strip().upper()
    item.is_star_note = bool(payload.is_star_note)
    item.star_note_rarity_tier = data.get("star_note_rarity_tier") or CollectionItem.StarNoteRarityTier.NONE
    item.paper_quality_designation = data.get("paper_quality_designation") or CollectionItem.PaperQualityDesignation.NONE
    item.goldback_state = (payload.goldback_state or "").strip()
    item.refiner_id = (payload.refiner_id or "").strip().lower()
    item.refiner_accreditation = data.get("refiner_accreditation") or CollectionItem.RefinerAccreditation.NONE
    item.assay_serial = (payload.assay_serial or "").strip()
    item.is_sealed_assay = bool(payload.is_sealed_assay)
    item.bar_dimensions_mm = (payload.bar_dimensions_mm or "").strip()
    item.composition = payload.composition
    item.gross_weight_grams = payload.gross_weight_grams
    item.diameter_mm = payload.diameter_mm
    item.thickness_mm = payload.thickness_mm
    item.edge_type = payload.edge_type
    item.designer = payload.designer
    item.catalog_numbers = payload.catalog_numbers
    if payload.variety_candidates:
        attrs = dict(item.attributes or {})
        attrs["variety_candidates"] = payload.variety_candidates
        item.attributes = attrs
    _apply_card_fields(item, payload.dict())
    from apps.catalog.canonical_identity import canonicalize_collection_item
    from apps.catalog.silverback import apply_published_silverback_weight

    apply_published_silverback_weight(item)
    if payload.intake_source in {
        CollectionItem.IntakeSource.CAMERA,
        CollectionItem.IntakeSource.UPLOAD,
        CollectionItem.IntakeSource.CSV,
    }:
        canonicalize_collection_item(item)

    # Hydrate empty factual fields from local static reference + candidate specs
    from apps.catalog.hydration import (
        enrich_item_from_new_corpus_fields,
        hydrate_from_static_match,
        hydrate_item_from_sources,
    )
    from apps.catalog.reference_catalog import match_static_reference

    candidate_specs = {
        "mintage": payload.mintage,
        "mint_mark": payload.mint_mark,
        "composition": payload.composition,
        "diameter_mm": payload.diameter_mm,
        "thickness_mm": payload.thickness_mm,
        "edge_type": payload.edge_type,
        "designer": payload.designer,
        "variety": payload.variety,
        "is_key_date": payload.is_key_date,
        "friedberg_number": payload.friedberg_number,
        "pick_number": payload.pick_number,
        "fancy_serial_tags": payload.fancy_serial_tags,
        "variety_candidates": payload.variety_candidates,
        "catalog_numbers": payload.catalog_numbers,
        "vam_number": data["vam_number"],
        "fs_number": data["fs_number"],
        "breen_number": data["breen_number"],
        "overton_number": data["overton_number"],
        "sheldon_number": data["sheldon_number"],
        "coneca_number": data["coneca_number"],
        "snow_number": data["snow_number"],
        "attribution_status": data["attribution_status"],
        "error_classification": data["error_classification"],
        "pmd_type": data["pmd_type"],
        "error_type": payload.error_type,
    }
    # Mark explicitly provided create fields as USER when non-empty so later AI cannot clobber
    prov = dict(item.specs_provenance or {})
    default_enums = {
        "attribution_status": CollectionItem.AttributionStatus.UNCHECKED,
        "error_classification": CollectionItem.ErrorClassification.NONE,
        "pmd_type": CollectionItem.PmdType.NONE,
    }
    for field, val in candidate_specs.items():
        if val not in (None, "", [], {}, False) or (field == "is_key_date" and payload.is_key_date):
            if field in {
                "mintage",
                "mint_mark",
                "composition",
                "diameter_mm",
                "thickness_mm",
                "edge_type",
                "designer",
                "variety",
                "friedberg_number",
                "pick_number",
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
                "error_type",
                "is_key_date",
                "fancy_serial_tags",
                "catalog_numbers",
            }:
                # Intake-provided values are treated as USER when the client sent them
                if field == "is_key_date":
                    if payload.is_key_date:
                        prov[field] = "USER"
                elif field in default_enums:
                    if val != default_enums[field]:
                        prov[field] = "USER"
                elif val not in (None, "", [], {}):
                    prov[field] = "USER"
    item.specs_provenance = prov

    query = " ".join(
        p
        for p in [
            payload.year,
            payload.mint_mark,
            payload.series,
            payload.title,
            payload.denomination,
            payload.friedberg_number,
        ]
        if p
    )
    static_match = match_static_reference(query, {"year": payload.year, "catalog_number": payload.friedberg_number})
    hydrate_from_static_match(item, static_match, save=False)
    if any(v not in (None, "", [], {}) for v in candidate_specs.values()):
        hydrate_item_from_sources(item, [("STATIC", candidate_specs)], save=False)

    taxonomy_path = (payload.taxonomy_path or "").strip()
    if taxonomy_path:
        segments = [p for p in taxonomy_path.split("/") if p.strip()]
        node = ensure_path(segments, grounded=False)
        if node is not None:
            apply_assignment(item, assignment_from_node(node), override=True)
        else:
            item.taxonomy_path = "/".join(segments)[:240]

    if item.category != CollectionItem.Category.SLAB:
        item.grading_service = CollectionItem.GradingService.NONE
        item.grade = ""
        item.cert_number = ""
        item.slab_designation = ""
        item.cert_verification_status = ""
        item.cert_verification_source = ""
        item.cert_verification_url = ""
        item.cert_verified_at = None
    _apply_grading_modifier_rules(
        item,
        explicit_numeric_grade=data.get("numeric_grade"),
        has_explicit_numeric=data.get("numeric_grade") is not None,
    )
    enrich_item_from_new_corpus_fields(item, save=False)
    item.save()
    refresh_item_melt_from_latest_spot(item)

    from apps.catalog.auto_sort import enqueue_item_auto_sort

    if not item.sort_override:
        enqueue_item_auto_sort(item)

    job_id: UUID | None = None
    if payload.auto_appraise and payload.intake_source in {
        CollectionItem.IntakeSource.CAMERA,
        CollectionItem.IntakeSource.UPLOAD,
    }:
        job = start_appraisal_job(item, request.workspace)
        job_id = job.id

    from apps.dealer_desk.services import WantListMatcherService

    matches = WantListMatcherService.match_item(item)
    return Status(201, _item_to_out(item, appraisal_job_id=job_id, want_list_matches=matches))


@catalog_router.post("/items/bulk-delete", response=BulkDeleteOut)
@transaction.atomic
def bulk_delete_items(request, payload: BulkDeleteIn):
    require_editor(request)
    if not payload.item_ids:
        return BulkDeleteOut(deleted_count=0)
    qs = CollectionItem.objects.filter(
        workspace=request.workspace, id__in=payload.item_ids
    ).prefetch_related("photos")
    items = list(qs)
    for item in items:
        for photo in item.photos.all():
            _delete_photo_files(photo)
    CollectionItem.objects.filter(
        workspace=request.workspace, id__in=[item.id for item in items]
    ).delete()
    return BulkDeleteOut(deleted_count=len(items))


@catalog_router.post("/items/bulk-update", response=BulkUpdateOut)
@transaction.atomic
def bulk_update_items(request, payload: BulkUpdateIn):
    require_editor(request)
    if not payload.item_ids:
        return BulkUpdateOut(updated_count=0)

    if payload.category is not None and payload.category not in dict(CollectionItem.Category.choices):
        raise HttpError(400, f"Invalid category: {payload.category}")
    if payload.status is not None and payload.status not in dict(CollectionItem.Status.choices):
        raise HttpError(400, f"Invalid status: {payload.status}")
    if payload.metal_type is not None:
        from apps.catalog.importer import normalize_metal_type

        payload.metal_type = normalize_metal_type(str(payload.metal_type))
        if payload.metal_type not in dict(CollectionItem.MetalType.choices):
            raise HttpError(400, f"Invalid metal_type: {payload.metal_type}")
    if payload.grading_service is not None and payload.grading_service not in dict(
        CollectionItem.GradingService.choices
    ):
        raise HttpError(400, f"Invalid grading_service: {payload.grading_service}")

    target_container = None
    update_container = False
    if payload.clear_container:
        update_container = True
        target_container = None
    elif payload.container_id is not None:
        update_container = True
        target_container = _validate_container(request.workspace, payload.container_id)

    items = list(
        CollectionItem.objects.filter(workspace=request.workspace, id__in=payload.item_ids)
    )
    if not items:
        return BulkUpdateOut(updated_count=0)

    if payload.status in HOLD_BLOCKED_STATUSES:
        assert_not_on_hold(
            [it for it in items if it.status != payload.status],
            request=request,
            override_reason=payload.hold_override_reason,
            action=f"status:{payload.status}",
        )

    if payload.status is not None and payload.status != CollectionItem.Status.SOLD:
        reactivating = sum(
            1 for it in items if it.status == CollectionItem.Status.SOLD
        )
        if reactivating > 0:
            assert_can_add_active_items(request.workspace.owner, adding=reactivating)

    from apps.valuation.services import refresh_item_melt_from_latest_spot

    add_tags = [t.strip() for t in (payload.add_tags or []) if t.strip()]
    remove_tags_set = {t.strip().lower() for t in (payload.remove_tags or []) if t.strip()}

    for item in items:
        if payload.category is not None:
            item.category = (
                CollectionItem.Category.COIN
                if payload.category == CollectionItem.Category.FLIPPER
                else payload.category
            )
        if payload.status is not None:
            item.status = payload.status
        if update_container:
            item.container = target_container
        if payload.metal_type is not None:
            item.metal_type = payload.metal_type
        if payload.grading_service is not None:
            item.grading_service = payload.grading_service
        if payload.clear_slab:
            prev_service = item.grading_service
            item.grading_service = CollectionItem.GradingService.NONE
            item.grade = ""
            item.cert_number = ""
            if item.category == CollectionItem.Category.SLAB:
                if prev_service in (
                    CollectionItem.GradingService.PMG,
                    CollectionItem.GradingService.PCGS_BANKNOTE,
                ):
                    item.category = CollectionItem.Category.PAPER
                elif prev_service in CollectionItem.CARD_GRADING_SERVICES:
                    item.category = CollectionItem.Category.CARD
                else:
                    item.category = CollectionItem.Category.COIN
            item.slab_designation = ""
            if isinstance(item.attributes, dict) and "slab_designation" in item.attributes:
                attrs = dict(item.attributes)
                attrs.pop("slab_designation", None)
                item.attributes = attrs
            if isinstance(item.specs_provenance, dict):
                prov = dict(item.specs_provenance)
                for key in ("grading_service", "grade", "cert_number"):
                    prov.pop(key, None)
                item.specs_provenance = prov
        if add_tags or remove_tags_set:
            existing = list(item.tags or [])
            if remove_tags_set:
                existing = [t for t in existing if t.lower() not in remove_tags_set]
            existing_lower = {t.lower() for t in existing}
            for t in add_tags:
                if t.lower() not in existing_lower:
                    existing.append(t)
                    existing_lower.add(t.lower())
            item.tags = existing

        item.save()
        if payload.metal_type is not None:
            refresh_item_melt_from_latest_spot(item)
        if (
            payload.status == CollectionItem.Status.SOLD
            and item.ownership_type == CollectionItem.OwnershipType.CONSIGNED_IN
        ):
            from apps.dealer_desk.services import sync_consignment_on_item_sold

            sync_consignment_on_item_sold(item)

    return BulkUpdateOut(updated_count=len(items))


class ResortOut(Schema):
    queued_count: int


@catalog_router.post("/items/resort", response=ResortOut)
def resort_workspace_items(request):
    from apps.catalog.auto_sort import enqueue_workspace_resort

    require_editor(request)
    queued = enqueue_workspace_resort(request.workspace.id)
    return ResortOut(queued_count=queued)


@catalog_router.post("/items/check-duplicate", response=CheckDuplicateOut)
def check_duplicate_item(request, payload: CheckDuplicateIn):
    """Canonical workspace-scoped duplicate check for cert_number, serial_number, and assay_serial."""
    require_editor(request)
    match = find_duplicate_item(
        request.workspace,
        cert_number=payload.cert_number,
        serial_number=payload.serial_number,
        assay_serial=payload.assay_serial,
        category=(
            CollectionItem.Category.COIN
            if payload.category == CollectionItem.Category.FLIPPER
            else payload.category
        ),
        title=payload.title,
        exclude_item_id=payload.exclude_item_id,
    )
    return {"duplicate": match is not None, "match": match}


@catalog_router.get("/items/{item_id}", response=ItemOut)
def get_item(request, item_id: UUID):
    item = get_object_or_404(
        CollectionItem.objects.select_related("container", "workspace").prefetch_related("photos"),
        id=item_id,
        workspace=request.workspace,
    )
    return _item_to_out(item)


SPEC_FIELDS = {
    "title",
    "estimated_grade",
    "mint_mark",
    "mintage",
    "is_key_date",
    "key_date_tier",
    "survival_estimate_total",
    "survival_estimate_ms65",
    "cert_population",
    "cert_population_higher",
    "transition_variant",
    "variety",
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
    "fancy_serial_tags",
    "frb_district",
    "series_year",
    "treasurer_signature",
    "secretary_signature",
    "seal_color",
    "is_star_note",
    "star_note_rarity_tier",
    "paper_quality_designation",
    "goldback_state",
    "refiner_id",
    "refiner_accreditation",
    "assay_serial",
    "is_sealed_assay",
    "bar_dimensions_mm",
    "composition",
    "gross_weight_grams",
    "diameter_mm",
    "thickness_mm",
    "edge_type",
    "designer",
    "catalog_numbers",
}


@catalog_router.patch("/items/{item_id}", response=ItemOut)
@transaction.atomic
def update_item(request, item_id: UUID, payload: ItemPatch):
    require_editor(request)
    item = get_object_or_404(
        CollectionItem.objects.select_related("container", "workspace").prefetch_related("photos"),
        id=item_id,
        workspace=request.workspace,
    )
    data = payload.dict(exclude_unset=True)
    hold_override_reason = data.pop("hold_override_reason", None)
    _validate_item_choices_and_bounds(data)
    if (
        data.get("status") in HOLD_BLOCKED_STATUSES
        and data["status"] != item.status
    ):
        assert_not_on_hold(
            item, request=request, override_reason=hold_override_reason, action=f"status:{data['status']}"
        )
    if (
        item.status == CollectionItem.Status.SOLD
        and "status" in data
        and data["status"] is not None
        and data["status"] != CollectionItem.Status.SOLD
    ):
        assert_can_add_active_items(request.workspace.owner, adding=1)
    if "quantity" in data and (data["quantity"] is None or data["quantity"] < 1):
        raise HttpError(400, "quantity must be at least 1")
    if "cert_number" in data:
        data["cert_number"] = (data["cert_number"] or "").strip()
        _check_duplicate_cert_number(
            request.workspace, data["cert_number"], exclude_item_id=item.id
        )
    if "serial_number" in data:
        data["serial_number"] = (data["serial_number"] or "").strip()
        _check_duplicate_serial_number(
            request.workspace,
            data["serial_number"],
            category=data.get("category") or item.category,
            title=data.get("title") or item.title,
            exclude_item_id=item.id,
        )
    if "assay_serial" in data:
        data["assay_serial"] = (data["assay_serial"] or "").strip()
        if data["assay_serial"]:
            _check_duplicate_serial_number(
                request.workspace,
                data["assay_serial"],
                category=data.get("category") or item.category,
                title=data.get("title") or item.title,
                exclude_item_id=item.id,
            )
            if not (data.get("serial_number") if "serial_number" in data else item.serial_number):
                data["serial_number"] = data["assay_serial"]
    if "container_id" in data:
        item.container = _validate_container(request.workspace, data.pop("container_id"))
    taxonomy_path = data.pop("taxonomy_path", None)
    lock_market_value = data.pop("lock_market_value", None)
    variety_candidates = data.pop("variety_candidates", None)
    prev_market_value_unit = item.market_value_unit
    provenance = dict(item.specs_provenance or {})
    card_updates = {f: data.pop(f) for f in CARD_ATTRIBUTE_FIELDS if f in data}
    audit_before = {f: getattr(item, f, None) for f in data if f in _EDITABLE_ITEM_FIELDS}
    for field, value in data.items():
        if field not in _EDITABLE_ITEM_FIELDS:
            continue
        setattr(item, field, value)
        if field in SPEC_FIELDS:
            if value not in (None, "", {}, False) or (field == "is_key_date" and value is False):
                # Any value that gets here (including an explicit false key-date flag) locks the field.
                provenance[field] = "USER"
            else:
                provenance.pop(field, None)
    if variety_candidates is not None:
        attrs = dict(item.attributes or {})
        attrs["variety_candidates"] = variety_candidates
        item.attributes = attrs
    if card_updates:
        _apply_card_fields(item, card_updates, provenance=provenance)
    if lock_market_value is True:
        provenance["market_value_unit"] = "USER"
    elif lock_market_value is False:
        provenance.pop("market_value_unit", None)
    item.specs_provenance = provenance
    if taxonomy_path is not None:
        path = (taxonomy_path or "").strip()
        if path:
            segments = [p for p in path.split("/") if p.strip()]
            node = ensure_path(segments, grounded=False)
            if node is not None:
                apply_assignment(item, assignment_from_node(node), override=True)
            else:
                item.taxonomy_node = None
                item.taxonomy_path = "/".join(segments)[:240]
            item.sort_updated_at = timezone.now()
        else:
            item.taxonomy_node = None
            item.taxonomy_path = ""
    if ("sort_category" in data or "sort_subcategory" in data) and data.get("sort_override") is not False:
        item.sort_override = True
        item.sort_updated_at = timezone.now()
    if "market_value_unit" in data and item.market_value_unit != prev_market_value_unit:
        item.valued_at = timezone.now()
    if item.category != CollectionItem.Category.SLAB:
        item.grading_service = CollectionItem.GradingService.NONE
        item.grade = ""
        item.cert_number = ""
        item.slab_designation = ""
        item.cert_verification_status = ""
        item.cert_verification_source = ""
        item.cert_verification_url = ""
        item.cert_verified_at = None
    _apply_grading_modifier_rules(
        item,
        explicit_numeric_grade=data.get("numeric_grade"),
        has_explicit_numeric="numeric_grade" in data,
    )
    item.save()

    if audit_before and request.headers.get("X-Staff-Token"):
        from apps.pos.services import log_inventory_edit

        log_inventory_edit(request, item, audit_before)

    if item.status == CollectionItem.Status.SOLD and item.ownership_type == CollectionItem.OwnershipType.CONSIGNED_IN:
        from apps.dealer_desk.services import sync_consignment_on_item_sold

        sync_consignment_on_item_sold(item)

    if data.get("sort_override") is False:
        from apps.catalog.auto_sort import enqueue_item_auto_sort

        enqueue_item_auto_sort(item, force=True)

    from apps.valuation.services import refresh_item_melt_from_latest_spot

    refresh_item_melt_from_latest_spot(item)
    return _item_to_out(item)


@catalog_router.post("/items/{item_id}/duplicate", response={201: ItemOut})
@transaction.atomic
@catalog_router.post("/items/{item_id}/duplicate", response={201: ItemOut})
@transaction.atomic
def duplicate_item(request, item_id: UUID):
    from apps.catalog.auto_sort import enqueue_item_auto_sort
    from apps.valuation.services import refresh_item_melt_from_latest_spot

    require_editor(request)
    assert_can_add_active_items(request.workspace.owner, adding=1)
    src = get_object_or_404(
        CollectionItem.objects.select_related("container"),
        id=item_id,
        workspace=request.workspace,
    )
    suffix = " (Copy)"
    base_title = src.title[: 200 - len(suffix)] if len(src.title) + len(suffix) > 200 else src.title
    cloned = CollectionItem.objects.create(
        workspace=request.workspace,
        container=src.container,
        category=src.category,
        status=CollectionItem.Status.IN_COLLECTION,
        title=f"{base_title}{suffix}",
        country=src.country,
        year=src.year,
        mint_or_refiner=src.mint_or_refiner,
        denomination=src.denomination,
        series=src.series,
        quantity=src.quantity,
        metal_type=src.metal_type,
        weight_value=src.weight_value,
        weight_unit=src.weight_unit,
        purity=src.purity,
        grading_service=src.grading_service,
        cert_number="",
        grade=src.grade,
        estimated_grade=src.estimated_grade,
        serial_number=src.serial_number,
        purchase_price=src.purchase_price,
        purchase_date=src.purchase_date,
        vendor=src.vendor,
        sold_price=None,
        sold_date=None,
        market_value_unit=src.market_value_unit,
        valuation_source=src.valuation_source,
        is_estimate=src.is_estimate,
        mint_mark=src.mint_mark,
        mintage=src.mintage,
        variety=src.variety,
        composition=src.composition,
        gross_weight_grams=src.gross_weight_grams,
        diameter_mm=src.diameter_mm,
        thickness_mm=src.thickness_mm,
        edge_type=src.edge_type,
        designer=src.designer,
        catalog_numbers=dict(src.catalog_numbers or {}),
        attributes=dict(src.attributes or {}),
        tags=list(src.tags or []),
        notes=src.notes,
        intake_source=CollectionItem.IntakeSource.MANUAL,
    )
    refresh_item_melt_from_latest_spot(cloned)
    enqueue_item_auto_sort(cloned)
    cloned = (
        CollectionItem.objects.select_related("container")
        .prefetch_related("photos")
        .get(id=cloned.id)
    )
    return Status(201, _item_to_out(cloned))


@catalog_router.delete("/items/{item_id}", response={204: None})
@transaction.atomic
def delete_item(request, item_id: UUID):
    """Delete item + photos in one transaction; storage cleanup runs only after commit."""
    require_editor(request)
    item = get_object_or_404(CollectionItem, id=item_id, workspace=request.workspace)
    for photo in item.photos.all():
        _delete_photo_files(photo)
    item.delete()
    return Status(204, None)


# ---------------------------------------------------------------------------
# Multi-Photo Management
# ---------------------------------------------------------------------------


_PAPER_GRADING_SERVICES = frozenset(
    {
        CollectionItem.GradingService.PMG,
        CollectionItem.GradingService.PCGS_BANKNOTE,
    }
)

_RECTANGULAR_DOCUMENT_LABELS = frozenset(
    {
        ItemPhoto.Label.RECEIPT,
        ItemPhoto.Label.SLAB_LABEL,
        ItemPhoto.Label.SLAB_FRONT,
        ItemPhoto.Label.SLAB_BACK,
        ItemPhoto.Label.ASSAY,
    }
)

_FACE_TO_SLAB_LABEL = {
    ItemPhoto.Label.OBVERSE: ItemPhoto.Label.SLAB_FRONT,
    ItemPhoto.Label.REVERSE: ItemPhoto.Label.SLAB_BACK,
}


def _should_extract_coin_from_slab(item: CollectionItem, label: str) -> bool:
    """Return True when an OBVERSE/REVERSE/OTHER upload may contain a circular coin inside a grading slab."""
    if label in _RECTANGULAR_DOCUMENT_LABELS:
        return False
    if item.is_card_item:
        return False
    if item.category in (CollectionItem.Category.PAPER, CollectionItem.Category.BAR):
        return False
    if item.grading_service in _PAPER_GRADING_SERVICES:
        return False
    return True


def _should_split_graded_slab_photos(
    item: CollectionItem, label: str, *, do_clean_cutout: bool
) -> bool:
    """Slabs keep only tight front/back holder photos rather than splitting out coin circles."""
    del item, label, do_clean_cutout
    return False


def _upsert_item_photo(
    *,
    item: CollectionItem,
    workspace,
    label: str,
    processed_bytes: bytes,
    width: int,
    height: int,
    ext: str,
    is_primary: bool,
) -> ItemPhoto:
    """Replace any existing photo with the same label, then create a new one."""
    for old in list(item.photos.filter(label=label)):
        was_primary = old.is_primary
        _delete_photo_files(old)
        old.delete()
        if was_primary and not is_primary:
            is_primary = True
    if is_primary:
        item.photos.update(is_primary=False)
    thumb_content: ContentFile | None = None
    try:
        thumb_bytes, _, _, thumb_ext = generate_image_thumbnail(processed_bytes)
        thumb_content = ContentFile(thumb_bytes, name=f"thumb-{label.lower()}.{thumb_ext}")
    except Exception:
        thumb_content = None
    next_order = item.photos.count() + 1
    created = ItemPhoto.objects.create(
        workspace=workspace,
        item=item,
        image=ContentFile(processed_bytes, name=f"photo-{label.lower()}.{ext}"),
        thumbnail=thumb_content,
        label=label,
        is_primary=is_primary,
        sort_order=next_order,
        width=width,
        height=height,
    )
    apply_variants(created, processed_bytes)
    return created


def _item_shape_hint(item: CollectionItem, label: str) -> str | None:
    """Return 'bar', 'note', 'rect', 'slab', or 'coin' so cropping/masking snaps cleanly to item edges."""
    if label in _RECTANGULAR_DOCUMENT_LABELS:
        return None

    tax = (item.taxonomy_path or "").strip()
    tax_l = tax.lower()
    # Taxonomy-aware defaults (branch names from seed tree).
    if "goldback" in tax_l or "silverback" in tax_l:
        return "note"
    if "/frack" in f"/{tax_l}" or tax_l.endswith("frack"):
        return "rect"
    if "flip-2x2" in tax_l or item.category == CollectionItem.Category.FLIPPER:
        return "coin"
    if item.category == CollectionItem.Category.BAR or tax.startswith("Bars"):
        return "bar"
    if item.category == CollectionItem.Category.ROUND and item.grading_service in (
        "",
        CollectionItem.GradingService.NONE,
    ):
        return "coin"
    if item.is_card_item or item.grading_service in CollectionItem.CARD_GRADING_SERVICES:
        return "rect"
    # Coin slab services (NGC/PCGS/ICG/…) win over a mistaken PAPER category — never note-crop holders.
    # Guard against raw COIN/ROUND items carrying a stray grading_service with no grade or cert.
    has_grade_or_cert = bool((item.grade or "").strip() or (item.cert_number or "").strip())
    if item.category == CollectionItem.Category.SLAB or (
        item.grading_service not in ("", CollectionItem.GradingService.NONE)
        and item.grading_service not in _PAPER_GRADING_SERVICES
        and item.grading_service not in CollectionItem.CARD_GRADING_SERVICES
        and (
            item.category not in (CollectionItem.Category.COIN, CollectionItem.Category.ROUND)
            or has_grade_or_cert
        )
    ):
        return "slab"
    if item.category == CollectionItem.Category.PAPER or item.grading_service in _PAPER_GRADING_SERVICES:
        return "note"
    # Taxonomy/title often say Paper Currency while category stays OTHER (novelty foil notes).
    if (
        tax_l.startswith("paper")
        or "paper currency" in tax_l
        or "banknote" in tax_l
        or "goldback" in tax_l
        or "silverback" in tax_l
    ):
        return "note"
    # Front/Back consistency & CoA/Assay pre-check: never crop an assay card or proof set as a bare coin
    card_text = f"{item.title} {item.notes}".lower()
    if any(k in card_text for k in ("certificate of authenticity", "assay", "proof set", "themed card", "frack")):
        return "rect"
    if (
        "playboy" in card_text
        or "payboy" in card_text
        or "$100" in card_text
        or "$50" in card_text
        or "$20" in card_text
        or "$10" in card_text
        or "$5" in card_text
        or "$1" in card_text
        or (
            any(k in card_text for k in ("goldback", "silverback", "banknote", "mythic bucks", "novelty"))
            and any(
                k in card_text
                for k in ("bill", "note", "currency", "bucks", "banknote", "goldback", "silverback", "$")
            )
        )
    ):
        return "note"
    sibling = item.photos.exclude(label=label).filter(width__isnull=False, height__isnull=False).first()
    if sibling and sibling.width and sibling.height:
        aspect = max(sibling.width, sibling.height) / max(1, min(sibling.width, sibling.height))
        # Flip holders are near-square; do not steal coin-primary cutouts via sibling aspect.
        if aspect >= 1.25 and item.category != CollectionItem.Category.FLIPPER:
            return "rect"
    if item.category in (
        CollectionItem.Category.COIN,
        CollectionItem.Category.ROUND,
        CollectionItem.Category.FLIPPER,
    ) and (
        item.grading_service in ("", CollectionItem.GradingService.NONE)
        or not has_grade_or_cert
    ):
        return "coin"
    return None


class StagedPhotoAttachItem(Schema):
    staged_id: str
    label: str = ItemPhoto.Label.OBVERSE
    is_primary: bool = False
    auto_crop: bool = True
    clean_cutout: bool = False
    shape_hint: str | None = None


class AttachStagedPhotosIn(Schema):
    photos: list[StagedPhotoAttachItem]


@catalog_router.post("/items/{item_id}/attach-staged-photos", response={201: list[PhotoOut]})
@transaction.atomic
def attach_staged_item_photos(
    request,
    item_id: UUID,
    payload: AttachStagedPhotosIn,
):
    """Attach staged images from a prior /vision/identify call without re-uploading."""
    from django.core.files.uploadedfile import SimpleUploadedFile

    from apps.vision.staged_media import get_staged_image

    require_editor(request)
    if not payload.photos or len(payload.photos) > 4:
        raise HttpError(400, "Between 1 and 4 staged photos are required.")
    attached: list[PhotoOut] = []
    for idx, entry in enumerate(payload.photos):
        staged = get_staged_image(str(request.workspace.id), entry.staged_id)
        if staged is None:
            raise HttpError(404, "Staged photo expired or not found.")
        raw_bytes, content_type = staged
        ext = "png" if "png" in content_type.lower() else "jpg"
        upload = SimpleUploadedFile(
            f"staged_{idx}.{ext}",
            raw_bytes,
            content_type=content_type,
        )
        res = _upload_item_photo_core(
            request,
            item_id,
            upload,
            entry.label,
            entry.is_primary,
            entry.auto_crop,
            entry.clean_cutout,
            entry.clean_cutout,
            entry.shape_hint,
            None,
        )
        photo_out = res.value if hasattr(res, "value") else res
        attached.append(photo_out)
    return Status(201, attached)


@catalog_router.post("/items/{item_id}/photos", response={201: PhotoOut})
@transaction.atomic
def upload_item_photo(
    request,
    item_id: UUID,
    file: UploadedFile = File(...),
    label: str = Form(ItemPhoto.Label.OBVERSE),
    is_primary: bool = Form(False),
    auto_crop: bool = Form(True),
    remove_background: bool = Form(False),
    clean_cutout: bool = Form(False),
    shape_hint: str | None = Form(None),
    replace_photo_id: UUID | None = Form(None),
):
    """Upload a photo. Honors an optional ``Idempotency-Key`` header: a retry with the same key
    returns the photo created by the first attempt instead of creating a duplicate.
    Pass ``replace_photo_id`` to replace an existing photo on this item in-place (e.g. manual crop)."""
    resolved_replace_id = replace_photo_id if isinstance(replace_photo_id, (UUID, str)) else None
    headers = getattr(request, "headers", None)
    key = ((headers.get("Idempotency-Key") if headers else None) or "").strip()[:128]
    if not key:
        return _upload_item_photo_core(
            request, item_id, file, label, is_primary, auto_crop,
            remove_background, clean_cutout, shape_hint, resolved_replace_id,
        )
    require_editor(request)
    existing = (
        PhotoUploadKey.objects.filter(
            workspace=request.workspace, item_id=item_id, key=key, photo__isnull=False
        )
        .select_related("photo")
        .first()
    )
    if existing is not None:
        return Status(201, _photo_to_out(existing.photo))
    result = _upload_item_photo_core(
        request, item_id, file, label, is_primary, auto_crop,
        remove_background, clean_cutout, shape_hint, resolved_replace_id,
    )
    photo_id = getattr(result.value if hasattr(result, "value") else result, "id", None)
    if photo_id:
        try:
            with transaction.atomic():
                PhotoUploadKey.objects.create(
                    workspace=request.workspace, item_id=item_id, key=key, photo_id=photo_id
                )
        except IntegrityError:
            # Concurrent retry won the race: drop this duplicate, return the winner's photo.
            winner = (
                PhotoUploadKey.objects.filter(workspace=request.workspace, item_id=item_id, key=key)
                .select_related("photo")
                .first()
            )
            dup = ItemPhoto.objects.filter(id=photo_id).first()
            if dup is not None and winner is not None and winner.photo_id != dup.id:
                _delete_photo_files(dup)
                dup.delete()
                return Status(201, _photo_to_out(winner.photo))
    return result


def _enforce_image_pixel_limits(raw_bytes: bytes) -> None:
    """Reject decompression bombs from the header alone (no full decode): 413 with a clear message."""
    from .image_io import MAX_IMAGE_EDGE, MAX_IMAGE_PIXELS, configure_image_decoders

    configure_image_decoders()
    try:
        with Image.open(io.BytesIO(raw_bytes)) as probe:
            width, height = probe.size
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise HttpError(
            413, "Image is too large to process. Resize it below 25 megapixels and try again."
        ) from exc
    except Exception:
        return  # malformed files are reported by the verify step with a 400
    if width * height > MAX_IMAGE_PIXELS or max(width, height) > MAX_IMAGE_EDGE:
        raise HttpError(
            413,
            f"Image is {width}x{height}px; the limit is {MAX_IMAGE_PIXELS // 1_000_000} megapixels "
            f"and {MAX_IMAGE_EDGE}px per side. Resize it and try again.",
        )


def _upload_item_photo_core(
    request,
    item_id: UUID,
    file: UploadedFile,
    label: str,
    is_primary: bool,
    auto_crop: bool,
    remove_background: bool,
    clean_cutout: bool,
    shape_hint: str | None,
    replace_photo_id: UUID | None = None,
):
    """
    Upload a photo. When ``auto_crop`` is true (default) the server detects the
    item's edges and crops to them. When ``remove_background`` or ``clean_cutout``
    is true, the server extracts a clean, transparent cutout (circular for coins,
    rectangular for slabs/notes). Clients send ``auto_crop=false`` when they
    have already cropped the photo. When ``replace_photo_id`` is provided, the
    existing photo record is updated in-place instead of creating a duplicate.
    """
    require_editor(request)
    item = get_object_or_404(CollectionItem, id=item_id, workspace=request.workspace)
    replace_photo: ItemPhoto | None = None
    if replace_photo_id is not None:
        replace_photo = get_object_or_404(
            ItemPhoto, id=replace_photo_id, item=item, workspace=request.workspace
        )
    if label not in dict(ItemPhoto.Label.choices):
        raise HttpError(400, f"Invalid photo label: {label}")

    file_size = getattr(file, "size", None)
    if file_size is not None and file_size > MAX_UPLOAD_BYTES:
        raise HttpError(400, "Uploaded photo exceeds 10 MB size limit.")

    file.seek(0)
    raw_bytes = file.read(MAX_UPLOAD_BYTES + 1)
    if not raw_bytes:
        raise HttpError(400, "Uploaded photo file is empty.")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HttpError(400, "Uploaded photo exceeds 10 MB size limit.")

    _enforce_image_pixel_limits(raw_bytes)
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.verify()
    except Exception as exc:
        raise HttpError(400, f"Invalid or unsupported image file: {exc}") from exc

    do_clean_cutout = bool(remove_background or clean_cutout)
    has_existing = item.photos.exists()
    make_primary = is_primary or not has_existing

    # Graded coin slabs: one Front/Back capture → coin cutout + full-holder companion.
    if replace_photo is None and _should_split_graded_slab_photos(item, label, do_clean_cutout=do_clean_cutout):
        try:
            coin_res, slab_res = extract_coin_and_slab_images(raw_bytes, enhance=True)
        except Exception as exc:
            raise HttpError(400, f"Invalid or unsupported image file: {exc}") from exc

        # When dual extract drops the holder (or returns nothing), recover a rectangular
        # slab cutout instead of leaving a circular porthole of the plastic holder.
        if slab_res is None:
            try:
                recovered = process_item_image(
                    raw_bytes,
                    clean_cutout=True,
                    enhance=True,
                    shape_hint="slab",
                    auto_crop=True,
                )
                rw, rh = recovered[1], recovered[2]
                recovered_bytes = recovered[0]
                # Accept only a tight holder cutout — never a full-frame phone portrait.
                with Image.open(io.BytesIO(recovered_bytes)) as recovered_img:
                    tight = _is_tight_slab_cutout(recovered_img.convert("RGBA"))
                if tight and (rh >= int(rw * 1.05) or coin_res is None):
                    slab_res = recovered
                    if coin_res is not None:
                        _cb, cw, ch, _ce = coin_res
                        if max(cw, ch) >= 0.72 * min(rw, rh):
                            coin_res = None
            except Exception:
                logger.debug("Graded-slab rectangular recovery failed", exc_info=True)

        # Prefer holder-only over a garbage circular face when recovery produced a slab.
        if slab_res is not None and coin_res is not None:
            _cb, cw, ch, _ce = coin_res
            if abs(cw - ch) < 40 and max(cw, ch) >= 0.72 * min(slab_res[1], slab_res[2]):
                coin_res = None

        # Never persist a coin-window circle as the sole vault face for a graded slab.
        # Dual extract often finds the inner coin while dropping an unclean holder; saving
        # that circle alone is what made "IDs as SLAB / crops as coin" happen in production.
        # Fall through to rectangular shape_hint=slab processing instead.
        if slab_res is None and coin_res is not None:
            coin_res = None

        if coin_res is not None or slab_res is not None:
            slab_label = _FACE_TO_SLAB_LABEL[label]
            photo: ItemPhoto | None = None

            # Prefer the full-holder companion as the vault hero. Window coin cutouts are often
            # glare-cropped and too small (see NGC arcade-token / ancient-slab scans).
            prefer_slab_primary = slab_res is not None

            if coin_res is not None:
                coin_bytes, cw, ch, cext = coin_res
                photo = _upsert_item_photo(
                    item=item,
                    workspace=request.workspace,
                    label=label,
                    processed_bytes=coin_bytes,
                    width=cw,
                    height=ch,
                    ext=cext,
                    is_primary=bool(
                        make_primary
                        and label == ItemPhoto.Label.OBVERSE
                        and not prefer_slab_primary
                    ),
                )

            slab_photo: ItemPhoto | None = None
            if slab_res is not None:
                slab_bytes, sw, sh, sext = slab_res
                slab_photo = _upsert_item_photo(
                    item=item,
                    workspace=request.workspace,
                    label=slab_label,
                    processed_bytes=slab_bytes,
                    width=sw,
                    height=sh,
                    ext=sext,
                    is_primary=bool(make_primary and prefer_slab_primary),
                )
                if photo is None:
                    photo = slab_photo
                make_primary = False
            elif photo is not None:
                make_primary = False

            if photo is None:
                raise HttpError(400, "Could not extract coin or slab cutout from the uploaded photo.")
            # Prefer returning the vault hero when dual-extract succeeded.
            return Status(201, _photo_to_out(slab_photo if (prefer_slab_primary and slab_photo) else photo))
        # else: fall through to rectangular slab processing below

    try:
        server_shape_hint = _item_shape_hint(item, label)
        effective_shape_hint = shape_hint or server_shape_hint
        # Client Capture defaults to coin; do not let that override paper/card/slab taxonomy.
        if (
            (shape_hint or "").lower() == "coin"
            and server_shape_hint in {"note", "rect", "slab", "bar"}
        ):
            effective_shape_hint = server_shape_hint
        if effective_shape_hint is None and label in (
            ItemPhoto.Label.SLAB_FRONT,
            ItemPhoto.Label.SLAB_BACK,
        ):
            effective_shape_hint = "slab"
        elif effective_shape_hint is None and label in _RECTANGULAR_DOCUMENT_LABELS:
            # Receipts, slab labels and assay cards are flat documents: crop to the
            # sheet's edges, never to a coin printed or pictured on them.
            effective_shape_hint = "rect"
        target_size: tuple[int, int] | None = None
        if auto_crop and label in (ItemPhoto.Label.OBVERSE, ItemPhoto.Label.REVERSE):
            sibling_label = (
                ItemPhoto.Label.REVERSE
                if label == ItemPhoto.Label.OBVERSE
                else ItemPhoto.Label.OBVERSE
            )
            sibling = (
                item.photos.filter(label=sibling_label, width__isnull=False, height__isnull=False)
                .first()
            )
            if sibling and sibling.width and sibling.height:
                target_size = (sibling.width, sibling.height)
        processed_bytes, width, height, ext = process_item_image(
            raw_bytes,
            clean_cutout=do_clean_cutout,
            enhance=True,
            shape_hint=effective_shape_hint,
            auto_crop=auto_crop,
            target_size=target_size,
        )
    except Exception as exc:
        raise HttpError(400, f"Invalid or unsupported image file: {exc}") from exc

    thumb_content: ContentFile | None = None
    try:
        thumb_bytes, _, _, thumb_ext = generate_image_thumbnail(processed_bytes)
        thumb_content = ContentFile(thumb_bytes, name=f"thumb-{label.lower()}.{thumb_ext}")
    except Exception:
        thumb_content = None

    if replace_photo is not None:
        old_name = replace_photo.image.name
        old_thumb_name = replace_photo.thumbnail.name if replace_photo.thumbnail else ""
        replace_primary = bool(is_primary or replace_photo.is_primary)
        if replace_primary:
            item.photos.exclude(id=replace_photo.id).update(is_primary=False)
        replace_photo.image.save(
            f"photo-{label.lower()}.{ext}",
            ContentFile(processed_bytes),
            save=False,
        )
        if thumb_content is not None:
            replace_photo.thumbnail.save(
                thumb_content.name,
                thumb_content,
                save=False,
            )
        replace_photo.label = label
        replace_photo.is_primary = replace_primary
        replace_photo.width = width
        replace_photo.height = height
        replace_photo.is_locked = not bool(auto_crop)
        replace_photo.save(
            update_fields=[
                "image",
                "thumbnail",
                "label",
                "is_primary",
                "width",
                "height",
                "is_locked",
            ]
        )
        apply_variants(replace_photo, processed_bytes)
        if old_name and old_name != replace_photo.image.name:
            replace_photo.image.storage.delete(old_name)
        if old_thumb_name and old_thumb_name != (
            replace_photo.thumbnail.name if replace_photo.thumbnail else ""
        ):
            replace_photo.thumbnail.storage.delete(old_thumb_name)
        return Status(201, _photo_to_out(replace_photo))

    if make_primary:
        item.photos.update(is_primary=False)

    next_order = item.photos.count() + 1
    photo = ItemPhoto.objects.create(
        workspace=request.workspace,
        item=item,
        image=ContentFile(processed_bytes, name=f"photo-{label.lower()}.{ext}"),
        thumbnail=thumb_content,
        label=label,
        is_primary=make_primary,
        sort_order=next_order,
        width=width,
        height=height,
        is_locked=not bool(auto_crop),
    )
    apply_variants(photo, processed_bytes)

    return Status(201, _photo_to_out(photo))


class RotatePhotoIn(Schema):
    degrees: int = 90


@catalog_router.post("/items/{item_id}/photos/{photo_id}/rotate", response=PhotoOut)
@transaction.atomic
def rotate_item_photo(request, item_id: UUID, photo_id: UUID, payload: RotatePhotoIn | None = None):
    require_editor(request)
    item = get_object_or_404(CollectionItem, id=item_id, workspace=request.workspace)
    photo = get_object_or_404(ItemPhoto, id=photo_id, item=item, workspace=request.workspace)
    degrees = payload.degrees if payload is not None else 90
    if degrees % 360 not in (90, 180, 270):
        raise HttpError(400, "degrees must be 90, 180, 270, or -90")

    with photo.image.open("rb") as fh:
        raw_bytes = fh.read()

    processed_bytes, width, height, ext = rotate_item_image(raw_bytes, degrees=degrees)
    old_name = photo.image.name
    old_thumb_name = photo.thumbnail.name if photo.thumbnail else ""
    photo.image.save(f"rotated-{photo.label.lower()}.{ext}", ContentFile(processed_bytes), save=False)
    try:
        thumb_bytes, _, _, thumb_ext = generate_image_thumbnail(processed_bytes)
        photo.thumbnail.save(
            f"thumb-rotated-{photo.label.lower()}.{thumb_ext}",
            ContentFile(thumb_bytes),
            save=False,
        )
    except Exception as exc:
        logger.debug("Rotated thumbnail generation failed for photo %s: %s", photo.id, exc)
    photo.width = width
    photo.height = height
    photo.is_locked = True
    photo.save(update_fields=["image", "thumbnail", "width", "height", "is_locked"])
    apply_variants(photo, processed_bytes)
    if old_name and old_name != photo.image.name:
        photo.image.storage.delete(old_name)
    if old_thumb_name and old_thumb_name != (photo.thumbnail.name if photo.thumbnail else ""):
        photo.thumbnail.storage.delete(old_thumb_name)

    return _photo_to_out(photo)


@catalog_router.patch("/items/{item_id}/photos/{photo_id}", response=PhotoOut)
@transaction.atomic
def update_item_photo_lock(request, item_id: UUID, photo_id: UUID, payload: PhotoLockIn):
    require_editor(request)
    item = get_object_or_404(CollectionItem, id=item_id, workspace=request.workspace)
    photo = get_object_or_404(ItemPhoto, id=photo_id, item=item, workspace=request.workspace)
    photo.is_locked = bool(payload.is_locked)
    if photo.is_locked:
        photo.cleanup_status = ItemPhoto.CleanupStatus.SKIPPED_LOCKED
        photo.save(update_fields=["is_locked", "cleanup_status"])
    else:
        photo.save(update_fields=["is_locked"])
    return _photo_to_out(photo)


@catalog_router.post("/items/{item_id}/photos/{photo_id}/revert", response=PhotoOut)
@transaction.atomic
def revert_item_photo(request, item_id: UUID, photo_id: UUID):
    require_editor(request)
    item = get_object_or_404(CollectionItem, id=item_id, workspace=request.workspace)
    photo = get_object_or_404(ItemPhoto, id=photo_id, item=item, workspace=request.workspace)
    if (
        not photo.original_image
        or not getattr(photo.original_image, "name", "")
        or (photo.original_expires_at is not None and photo.original_expires_at <= timezone.now())
    ):
        raise HttpError(400, "No reversible original photo backup is available.")

    with photo.original_image.open("rb") as fh:
        orig_bytes = fh.read()
    with Image.open(io.BytesIO(orig_bytes)) as img:
        orig_w, orig_h = img.size

    old_image_name = photo.image.name if photo.image else ""
    old_thumb_name = photo.thumbnail.name if photo.thumbnail else ""
    backup_name = photo.original_image.name
    storage = photo.image.storage if photo.image else photo.original_image.storage
    ext = backup_name.rsplit(".", 1)[-1].lower() if "." in backup_name else "jpg"

    photo.image.save(f"reverted-{photo.label.lower()}.{ext}", ContentFile(orig_bytes), save=False)
    try:
        thumb_bytes, _, _, thumb_ext = generate_image_thumbnail(orig_bytes, max_dimension=480)
        photo.thumbnail.save(f"thumb-reverted-{photo.label.lower()}.{thumb_ext}", ContentFile(thumb_bytes), save=False)
    except Exception as exc:
        logger.debug("Reverted thumbnail generation skipped for %s: %s", photo.id, exc)
    photo.original_image = None
    photo.original_expires_at = None
    photo.width = orig_w
    photo.height = orig_h
    photo.is_locked = True
    photo.cleanup_status = ItemPhoto.CleanupStatus.REVERTED
    photo.save()
    apply_variants(photo, orig_bytes)

    to_delete = [n for n in (old_image_name, old_thumb_name, backup_name) if n and n != photo.image.name]
    if storage and to_delete:
        transaction.on_commit(lambda: [storage.delete(n) for n in to_delete])
    return _photo_to_out(photo)


@catalog_router.patch("/items/{item_id}/photos/{photo_id}/primary", response=PhotoOut)
@transaction.atomic
def set_primary_photo(request, item_id: UUID, photo_id: UUID):
    require_editor(request)
    item = get_object_or_404(CollectionItem.objects.select_for_update(), id=item_id, workspace=request.workspace)
    photo = get_object_or_404(ItemPhoto, id=photo_id, item=item, workspace=request.workspace)
    item.photos.update(is_primary=False)
    photo.is_primary = True
    photo.save(update_fields=["is_primary"])
    return _photo_to_out(photo)


@catalog_router.delete("/items/{item_id}/photos/{photo_id}", response={204: None})
@transaction.atomic
def delete_item_photo(request, item_id: UUID, photo_id: UUID):
    require_editor(request)
    item = get_object_or_404(CollectionItem.objects.select_for_update(), id=item_id, workspace=request.workspace)
    photo = get_object_or_404(ItemPhoto, id=photo_id, item=item, workspace=request.workspace)
    was_primary = photo.is_primary
    _delete_photo_files(photo)
    photo.delete()
    if was_primary:
        replacement = item.photos.first()
        if replacement:
            replacement.is_primary = True
            replacement.save(update_fields=["is_primary"])
    return Status(204, None)


# ---------------------------------------------------------------------------
# Export & Bulk CSV Import
# ---------------------------------------------------------------------------


@catalog_router.get("/items/export/csv")
def export_items_csv(request):
    items_qs = CollectionItem.objects.filter(workspace=request.workspace).select_related("container")

    def _stream():
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "id",
            "title",
            "category",
            "status",
            "container",
            "quantity",
            "metal_type",
            "weight_value",
            "weight_unit",
            "purity",
            "fine_troy_oz",
            "grading_service",
            "cert_number",
            "grade",
            "serial_number",
            "purchase_price",
            "purchase_date",
            "melt_value_total",
            "market_value_total",
            "valuation_source",
            "is_estimate",
            "card_game",
            "set_name",
            "set_code",
            "card_number",
            "rarity",
            "card_finish",
            "card_edition",
            "language",
            "raw_condition",
        ])
        yield buf.getvalue()
        buf.seek(0)
        buf.truncate(0)
        for item in items_qs.iterator(chunk_size=500):
            attrs = item.attributes if isinstance(item.attributes, dict) else {}
            writer.writerow([
                _csv_safe_cell(cell)
                for cell in [
                    str(item.id),
                    item.title,
                    item.category,
                    item.status,
                    item.container.name if item.container else "",
                    item.quantity,
                    item.metal_type,
                    str(item.weight_value),
                    item.weight_unit,
                    str(item.purity),
                    str(item.fine_troy_oz),
                    item.grading_service,
                    item.cert_number,
                    item.grade,
                    item.serial_number,
                    str(item.purchase_price or ""),
                    str(item.purchase_date or ""),
                    str(item.total_melt_value),
                    str(item.total_market_value),
                    item.valuation_source,
                    str(item.is_estimate),
                    str(attrs.get("card_game") or ""),
                    str(attrs.get("set_name") or (item.series if item.is_card_item else "") or ""),
                    str(attrs.get("set_code") or ""),
                    str(attrs.get("card_number") or ""),
                    str(attrs.get("rarity") or ""),
                    str(attrs.get("card_finish") or ""),
                    str(attrs.get("card_edition") or ""),
                    str(attrs.get("language") or ""),
                    str(attrs.get("raw_condition") or ""),
                ]
            ])
            yield buf.getvalue()
            buf.seek(0)
            buf.truncate(0)

    resp = StreamingHttpResponse(_stream(), content_type="text/csv")
    resp["Content-Disposition"] = 'attachment; filename="stackerstash-collection.csv"'
    return resp


@catalog_router.get("/items/export/json")
def export_items_json(request):
    items_qs = (
        CollectionItem.objects.filter(workspace=request.workspace)
        .select_related("container")
        .prefetch_related("photos")
    )

    def _stream():
        yield "[\n"
        first = True
        for item in items_qs.iterator(chunk_size=500):
            chunk = json.dumps(_item_to_out(item).model_dump(mode="json"), indent=2)
            if first:
                yield chunk
                first = False
            else:
                yield ",\n" + chunk
        yield "\n]"

    resp = StreamingHttpResponse(_stream(), content_type="application/json")
    resp["Content-Disposition"] = 'attachment; filename="stackerstash-collection.json"'
    return resp


def _read_bounded_csv_bytes(file: UploadedFile) -> bytes:
    file.seek(0)
    raw_bytes = file.read(MAX_UPLOAD_BYTES + 1)
    if not raw_bytes or len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HttpError(400, "Uploaded CSV file must be non-empty and at most 10 MB.")
    return raw_bytes


@catalog_router.post("/items/import/csv", response=CsvImportResult)
def import_items_csv(request, file: UploadedFile = File(...)):
    require_editor(request)
    raw = _read_bounded_csv_bytes(file).decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(raw))
    if len(reader.fieldnames or []) > 100:
        raise HttpError(400, "CSV file exceeds maximum of 100 columns.")
    rows = list(reader)
    if len(rows) > 5000:
        raise HttpError(400, "CSV file exceeds maximum of 5000 rows per import.")
    created_count = 0
    errors: list[CsvImportRowError] = []

    initial_remaining = get_remaining_active_item_slots(request.workspace.owner)
    remaining = initial_remaining
    if initial_remaining == 0:
        has_active_rows = any(
            (r.get("title") or "").strip()
            and normalize_status(r.get("status")) != CollectionItem.Status.SOLD
            for r in rows
        )
        if has_active_rows:
            assert_can_add_active_items(request.workspace.owner, adding=1)

    for idx, row in enumerate(rows, start=2):
        title = (row.get("title") or "").strip()
        if not title:
            errors.append(CsvImportRowError(row=idx, error="Missing required 'title' column."))
            continue
        row_status = normalize_status(row.get("status"))
        if row_status != CollectionItem.Status.SOLD and remaining is not None:
            if remaining <= 0:
                errors.append(
                    CsvImportRowError(
                        row=idx,
                        error="Plan active item quota reached; remaining active items were skipped.",
                    )
                )
                continue
        try:
            qty = int(row.get("quantity") or 1)
            weight_val = Decimal(row.get("weight_value") or "0")
            purity_val = Decimal(row.get("purity") or "0.999")
            market_val = Decimal(row.get("market_value_unit") or row.get("market_value") or "0")
            purchase_val = (
                Decimal(row["purchase_price"]) if row.get("purchase_price") else None
            )
            cert_num = (row.get("cert_number") or "").strip()[:64]
            if cert_num and CollectionItem.objects.filter(
                workspace=request.workspace, cert_number__iexact=cert_num
            ).exists():
                raise ValueError(f"Duplicate cert_number '{cert_num}' in workspace.")
            created_item = CollectionItem.objects.create(
                workspace=request.workspace,
                title=title,
                category=normalize_category(row.get("category")),
                status=row_status,
                country=row.get("country") or "",
                year=row.get("year") or "",
                mint_or_refiner=row.get("mint_or_refiner") or "",
                quantity=max(1, qty),
                metal_type=normalize_metal_type(row.get("metal_type")),
                weight_value=weight_val,
                weight_unit=normalize_weight_unit(row.get("weight_unit")),
                purity=purity_val,
                grading_service=normalize_grading_service(row.get("grading_service")),
                cert_number=cert_num,
                grade=row.get("grade") or "",
                serial_number=row.get("serial_number") or "",
                purchase_price=purchase_val,
                market_value_unit=market_val,
                notes=row.get("notes") or "",
            )
            if row_status != CollectionItem.Status.SOLD and remaining is not None:
                remaining -= 1
            from apps.catalog.auto_sort import enqueue_item_auto_sort

            enqueue_item_auto_sort(created_item)
            from apps.dealer_desk.services import WantListMatcherService

            WantListMatcherService.match_item(created_item)
            created_count += 1
        except (InvalidOperation, ValueError) as exc:
            errors.append(CsvImportRowError(row=idx, error=str(exc)))

    return CsvImportResult(created_count=created_count, errors=errors)


@catalog_router.post("/items/import/preview", response=CsvImportPreviewOut)
def preview_items_csv_import(request, file: UploadedFile = File(...)):
    require_editor(request)
    preview = preview_csv(_read_bounded_csv_bytes(file))
    return CsvImportPreviewOut(
        detected_preset=preview.detected_preset,
        headers=preview.headers,
        target_fields=TARGET_FIELDS,
        suggested_mapping=preview.suggested_mapping,
        total_rows=preview.total_rows,
        sample_rows=preview.sample_rows,
        normalized_preview=preview.normalized_preview,
    )


@catalog_router.post("/items/import/mapped", response=MappedCsvImportResult)
def import_items_csv_mapped(
    request,
    file: UploadedFile = File(...),
    mapping: str = Form(""),
    import_photos: bool = Form(False),
):
    require_editor(request)
    raw_csv_bytes = _read_bounded_csv_bytes(file)
    parsed_mapping: dict[str, str] | None = None
    if mapping.strip():
        try:
            raw_map = json.loads(mapping)
            if not isinstance(raw_map, dict):
                raise HttpError(400, "mapping must be a JSON object.")
            parsed_mapping = {str(k): str(v) for k, v in raw_map.items() if v}
        except json.JSONDecodeError as exc:
            raise HttpError(400, f"Invalid mapping JSON: {exc}") from exc

    res = import_mapped_csv(
        raw_csv_bytes,
        workspace=request.workspace,
        mapping=parsed_mapping,
        import_photos=import_photos,
    )
    return MappedCsvImportResult(
        created_count=res.created_count,
        queued_appraisals=res.queued_appraisals,
        errors=[CsvImportRowError(**e) for e in res.errors],
        warnings=res.warnings,
    )


@catalog_router.get("/items/export/insurance-report")
def export_insurance_report(request):
    items = (
        CollectionItem.objects.filter(
            workspace=request.workspace,
            status=CollectionItem.Status.IN_COLLECTION,
        )
        .select_related("container")
        .prefetch_related("photos")
        .order_by("-market_value_unit")
    )
    total_market = sum((i.total_market_value for i in items), Decimal("0.00"))
    total_melt = sum((i.vault_melt_value for i in items), Decimal("0.00"))
    return {
        "generated_at": timezone.now().isoformat(),
        "workspace_name": request.workspace.name,
        "item_count": sum(i.quantity for i in items),
        "total_market_value": str(total_market),
        "total_melt_value": str(total_melt),
        "items": [
            {
                "title": i.title,
                "category": i.category,
                "quantity": i.quantity,
                "container": i.container.name if i.container else "Unassigned",
                "metal_type": i.metal_type,
                "fine_troy_oz": str(i.fine_troy_oz * i.quantity),
                "grading_service": i.grading_service,
                "cert_number": i.cert_number,
                "serial_number": i.serial_number,
                "replacement_value": str(i.total_market_value),
                "is_estimate": i.is_estimate,
            }
            for i in items
        ],
    }
