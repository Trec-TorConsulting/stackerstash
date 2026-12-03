"""Normalize vault items into channel-neutral listing records (title, copy, specifics, photos, price)."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.conf import settings

from apps.catalog.models import CollectionItem, ItemPhoto
from config.media_signing import build_signed_media_url

IMAGE_URL_TTL_SECONDS = 7 * 24 * 3600  # CSV importers fetch images later; signed URLs live 7 days.
MAX_IMAGES = 8

OBVERSE_LABELS = (ItemPhoto.Label.OBVERSE, ItemPhoto.Label.SLAB_FRONT)
REVERSE_LABELS = (ItemPhoto.Label.REVERSE, ItemPhoto.Label.SLAB_BACK)
SLAB_LABELS = (ItemPhoto.Label.SLAB_LABEL,)

_GRADER_LABELS = {
    CollectionItem.GradingService.NONE: "Uncertified",
    CollectionItem.GradingService.PCGS_BANKNOTE: "PCGS",
}


@dataclass
class ListingPhoto:
    photo: ItemPhoto
    role: str  # obverse | reverse | slab | extra

    @property
    def storage_name(self) -> str:
        return self.photo.image.name

    @property
    def signed_url(self) -> str:
        path = build_signed_media_url(self.photo.image.name, ttl_seconds=IMAGE_URL_TTL_SECONDS)
        return f"{settings.APP_BASE_URL}{path}" if path else ""


@dataclass
class ListingRecord:
    item: CollectionItem
    price: Decimal
    quantity: int
    title: str
    description: str
    specifics: dict[str, str]
    photos: list[ListingPhoto] = field(default_factory=list)
    cost_basis: Decimal | None = None

    @property
    def sku(self) -> str:
        return str(self.item.id)

    @property
    def image_urls(self) -> list[str]:
        return [url for url in (p.signed_url for p in self.photos) if url][:MAX_IMAGES]


def _text(value: Any) -> str:
    return str(value).strip() if value not in (None, "") else ""


def _fmt_decimal(value: Decimal | None, places: int = 3) -> str:
    if value is None:
        return ""
    quant = Decimal(1).scaleb(-places)
    text = format(value.quantize(quant).normalize(), "f")
    return text


def grader_name(item: CollectionItem) -> str:
    svc = item.grading_service
    return _GRADER_LABELS.get(svc, svc or "Uncertified") if svc else "Uncertified"


def unit_price(item: CollectionItem, override: Decimal | None = None) -> Decimal:
    """Asking price per unit: explicit override -> market value -> melt value."""
    if override is not None:
        return max(Decimal("0.00"), override).quantize(Decimal("0.01"))
    price = item.market_value_unit or Decimal("0")
    if price <= 0:
        price = item.melt_value_unit or Decimal("0")
    return price.quantize(Decimal("0.01"))


def unit_cost_basis(item: CollectionItem) -> Decimal | None:
    """Total cost basis for the whole item row (`purchase_price` is a lot total)."""
    return item.purchase_price


def item_specifics(item: CollectionItem) -> dict[str, str]:
    """Numismatic & bullion item specifics shared by eBay / Shopify / HiBid mappers."""
    specifics: dict[str, str] = {}
    if _text(item.year):
        specifics["Year"] = _text(item.year)
    mint = _text(item.mint_mark) or _text(item.mint_or_refiner)
    if mint:
        specifics["Mint Location"] = mint
    if item.is_graded or item.grading_service not in ("", CollectionItem.GradingService.NONE):
        specifics["Certification"] = grader_name(item)
        if _text(item.grade):
            specifics["Grade"] = _text(item.grade)
        if _text(item.cert_number):
            specifics["Certification Number"] = _text(item.cert_number)
    else:
        specifics["Certification"] = "Uncertified"
    if item.metal_type != CollectionItem.MetalType.NONE:
        specifics["Composition"] = _text(item.composition) or item.get_metal_type_display().split(" (")[0]
        if item.purity and item.purity > 0:
            specifics["Fineness"] = _fmt_decimal(item.purity, 4)
        if item.fine_troy_oz and item.fine_troy_oz > 0:
            specifics["Fine Weight (ozt)"] = _fmt_decimal(item.fine_troy_oz, 4)
    elif _text(item.composition):
        specifics["Composition"] = _text(item.composition)
    if _text(item.denomination):
        specifics["Denomination"] = _text(item.denomination)
    if _text(item.country):
        specifics["Country/Region of Origin"] = _text(item.country)
    if _text(item.series):
        specifics["Series"] = _text(item.series)
    if _text(item.variety):
        specifics["Variety"] = _text(item.variety)
    return specifics


def build_description(item: CollectionItem, specifics: dict[str, str]) -> str:
    """Listing copy: honors an AI/user-written description attribute, then appends key specifics."""
    attrs = item.attributes if isinstance(item.attributes, dict) else {}
    lead = _text(attrs.get("ai_description")) or _text(attrs.get("description")) or _text(item.notes)
    lines = [lead] if lead else [item.title]
    facts = [f"{k}: {v}" for k, v in specifics.items()]
    if facts:
        lines.append(" | ".join(facts))
    return "\n".join(lines)[:4000]


def select_photos(item: CollectionItem) -> list[ListingPhoto]:
    """Pick obverse / reverse / slab-label photos first, then remaining extras (no receipts)."""
    photos = list(item.photos.all())
    chosen: list[ListingPhoto] = []
    used: set = set()

    def take(labels, role: str, *, fallback_primary: bool = False) -> None:
        for p in photos:
            if p.id not in used and p.label in labels:
                chosen.append(ListingPhoto(p, role))
                used.add(p.id)
                return
        if fallback_primary:
            for p in photos:
                if p.id not in used and p.is_primary and p.label not in REVERSE_LABELS:
                    chosen.append(ListingPhoto(p, role))
                    used.add(p.id)
                    return

    take(OBVERSE_LABELS, "obverse", fallback_primary=True)
    take(REVERSE_LABELS, "reverse")
    take(SLAB_LABELS, "slab")
    for p in photos:
        if p.id not in used and p.label not in (ItemPhoto.Label.RECEIPT,) and len(chosen) < MAX_IMAGES:
            chosen.append(ListingPhoto(p, "extra"))
            used.add(p.id)
    return chosen


def build_listing(item: CollectionItem, *, price_override: Decimal | None = None) -> ListingRecord:
    specifics = item_specifics(item)
    return ListingRecord(
        item=item,
        price=unit_price(item, price_override),
        quantity=max(1, int(item.quantity or 1)),
        title=_text(item.title)[:200],
        description=build_description(item, specifics),
        specifics=specifics,
        photos=select_photos(item),
        cost_basis=unit_cost_basis(item),
    )
