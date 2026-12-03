"""File-based channel adapters (CSV / ZIP / Markdown) and the adapter registry.

Every adapter implements `ChannelAdapter.build(records, options) -> ExportArtifact`. Live API adapters
(eBay Inventory API, Shopify Admin API) live in `clients.py` behind the same registry.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from PIL import Image, ImageOps

from apps.catalog.models import CollectionItem
from config.csv_safety import csv_safe_cell

from . import channels as ch
from .listing import MAX_IMAGES, ListingPhoto, ListingRecord

EBAY_TITLE_MAX = 80
HIBID_MAX_IMAGE_EDGE = 2400


@dataclass
class ExportArtifact:
    filename: str
    content_type: str
    data: bytes
    row_count: int
    warnings: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)


class ChannelAdapter(ABC):
    channel: str = ""

    @abstractmethod
    def build(self, records: list[ListingRecord], options: dict[str, Any]) -> ExportArtifact: ...


# ---------------------------------------------------------------------------
# CSV helpers
# ---------------------------------------------------------------------------


def sanitize_csv_row(row: list[Any]) -> list[Any]:
    """Neutralize formula-injection payloads (`= + - @ \\t \\r` prefixes) in every cell of a row."""
    return [csv_safe_cell(cell) for cell in row]


def render_csv(headers: list[str], rows: list[list[Any]]) -> bytes:
    """Serialize `rows` to CSV bytes with each header and cell formula-injection safe."""
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(sanitize_csv_row(list(headers)))
    for row in rows:
        writer.writerow(sanitize_csv_row(list(row)))
    return buf.getvalue().encode("utf-8")


def _money(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "f")


def _clip(text: str, limit: int) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


# ---------------------------------------------------------------------------
# Whatnot
# ---------------------------------------------------------------------------

_WHATNOT_CATEGORY = {
    CollectionItem.Category.COIN: ("Coins & Paper Money", "Coins"),
    CollectionItem.Category.SLAB: ("Coins & Paper Money", "Graded Coins"),
    CollectionItem.Category.PAPER: ("Coins & Paper Money", "Paper Money"),
    CollectionItem.Category.BAR: ("Coins & Paper Money", "Bullion"),
    CollectionItem.Category.ROUND: ("Coins & Paper Money", "Bullion"),
    CollectionItem.Category.CARD: ("Trading Card Games", "Singles"),
}


def whatnot_category(item: CollectionItem) -> tuple[str, str]:
    return _WHATNOT_CATEGORY.get(item.category, ("Coins & Paper Money", "Other"))


class WhatnotCsvAdapter(ChannelAdapter):
    channel = ch.WHATNOT_CSV
    HEADERS = [
        "Category", "Sub Category", "Title", "Description", "Quantity", "Type", "Starting Price",
        "Shipping Profile", "Offerable", "Condition", "Cost Per Item", "SKU",
        *[f"Image URL {i}" for i in range(1, MAX_IMAGES + 1)],
    ]

    def build(self, records: list[ListingRecord], options: dict[str, Any]) -> ExportArtifact:
        listing_type = str(options.get("listing_type") or "AUCTION").upper()
        if listing_type not in {"AUCTION", "BUY_IT_NOW"}:
            raise ValueError("listing_type must be AUCTION or BUY_IT_NOW.")
        start_pct = Decimal(str(options.get("starting_bid_pct") or "100"))
        shipping_profile = str(options.get("shipping_profile") or "0-1 oz")
        rows: list[list[Any]] = []
        for rec in records:
            cat, sub = whatnot_category(rec.item)
            start = rec.price
            if listing_type == "AUCTION" and Decimal("0") < start_pct < Decimal("100"):
                start = (rec.price * start_pct / Decimal("100")).quantize(Decimal("0.01"))
            urls = rec.image_urls
            rows.append([
                cat, sub, _clip(rec.title, 100), rec.description,
                rec.quantity,
                "Auction" if listing_type == "AUCTION" else "Buy it Now",
                _money(start), shipping_profile, "TRUE" if listing_type == "BUY_IT_NOW" else "FALSE",
                "Graded" if rec.item.is_graded else "Ungraded",
                _money(rec.cost_basis / rec.quantity) if rec.cost_basis is not None else "",
                rec.sku,
                *[urls[i] if i < len(urls) else "" for i in range(MAX_IMAGES)],
            ])
        return ExportArtifact(
            filename="whatnot-bulk-listings.csv",
            content_type="text/csv",
            data=render_csv(self.HEADERS, rows),
            row_count=len(rows),
        )


# ---------------------------------------------------------------------------
# eBay Seller Hub (File Exchange)
# ---------------------------------------------------------------------------

# Default leaf categories (override with options["category_id"]).
EBAY_CATEGORY_IDS = {
    CollectionItem.Category.COIN: "11116",  # Coins & Paper Money > Coins: US
    CollectionItem.Category.SLAB: "11116",
    CollectionItem.Category.PAPER: "3412",  # Paper Money: US
    CollectionItem.Category.BAR: "39482",  # Bullion
    CollectionItem.Category.ROUND: "39482",
}
EBAY_DEFAULT_CATEGORY_ID = "11116"
EBAY_ITEM_SPECIFIC_COLUMNS = [
    "Year", "Mint Location", "Certification", "Certification Number", "Fineness", "Composition",
    "Grade", "Denomination", "Country/Region of Origin",
]


def ebay_category_id(item: CollectionItem) -> str:
    return EBAY_CATEGORY_IDS.get(item.category, EBAY_DEFAULT_CATEGORY_ID)


def ebay_condition_id(item: CollectionItem) -> str:
    """eBay coin/paper conditions are Graded (275000) / Ungraded (275010); bullion uses New (1000)."""
    if item.category in (CollectionItem.Category.BAR, CollectionItem.Category.ROUND):
        return "1000"
    return "275000" if item.is_graded else "275010"


class EbayCsvAdapter(ChannelAdapter):
    channel = ch.EBAY_CSV
    ACTION_HEADER = "*Action(SiteID=US|Country=US|Currency=USD|Version=1193)"
    HEADERS = [
        ACTION_HEADER, "CustomLabel", "*Category", "*Title", "*ConditionID", "PicURL", "*Description",
        "*Format", "*Duration", "*StartPrice", "*Quantity", "*Location",
        *[f"C:{name}" for name in EBAY_ITEM_SPECIFIC_COLUMNS],
    ]

    def build(self, records: list[ListingRecord], options: dict[str, Any]) -> ExportArtifact:
        fmt = str(options.get("format") or "FixedPrice")
        if fmt not in {"FixedPrice", "Chinese"}:
            raise ValueError("format must be FixedPrice or Chinese.")
        duration = "GTC" if fmt == "FixedPrice" else "Days_7"
        location = str(options.get("location") or "United States")
        rows: list[list[Any]] = []
        for rec in records:
            category_id = str(options.get("category_id") or ebay_category_id(rec.item))
            rows.append([
                "Add", rec.sku, category_id, _clip(rec.title, EBAY_TITLE_MAX),
                ebay_condition_id(rec.item),
                "|".join(rec.image_urls), rec.description, fmt, duration, _money(rec.price),
                rec.quantity, location,
                *[rec.specifics.get(name, "") for name in EBAY_ITEM_SPECIFIC_COLUMNS],
            ])
        return ExportArtifact(
            filename="ebay-file-exchange.csv",
            content_type="text/csv",
            data=render_csv(self.HEADERS, rows),
            row_count=len(rows),
        )


# ---------------------------------------------------------------------------
# HiBid / LiveAuctioneers
# ---------------------------------------------------------------------------


def _photo_to_jpeg(photo: ListingPhoto) -> bytes:
    with photo.photo.image.storage.open(photo.storage_name, "rb") as fh:
        with Image.open(fh) as img:
            img = ImageOps.exif_transpose(img)
            if img.mode != "RGB":
                img = img.convert("RGB")
            img.thumbnail((HIBID_MAX_IMAGE_EDGE, HIBID_MAX_IMAGE_EDGE))
            out = io.BytesIO()
            img.save(out, format="JPEG", quality=90, optimize=True)
            return out.getvalue()


class HiBidZipAdapter(ChannelAdapter):
    channel = ch.HIBID_ZIP
    HEADERS = [
        "Lot Number", "Title", "Description", "Category", "Quantity", "Starting Bid", "Reserve",
        "Estimate Low", "Estimate High", "Year", "Mint", "Grade", "Certification", "Cert Number",
        "Image 1", "Image 2", "Image 3", "SKU",
    ]

    def build(self, records: list[ListingRecord], options: dict[str, Any]) -> ExportArtifact:
        start_lot = int(options.get("start_lot") or 1)
        start_pct = Decimal(str(options.get("starting_bid_pct") or "50"))
        warnings: list[str] = []
        rows: list[list[Any]] = []
        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for idx, rec in enumerate(records):
                lot = start_lot + idx
                lot_tag = f"lot-{lot:04d}"
                image_names: list[str] = []
                for photo in rec.photos:
                    if photo.role == "extra" or len(image_names) >= 3:
                        continue
                    name = f"images/{lot_tag}-{photo.role}.jpg"
                    try:
                        zf.writestr(name, _photo_to_jpeg(photo))
                    except Exception:  # noqa: BLE001 - one bad image must not abort the batch
                        warnings.append(f"{rec.title}: could not read {photo.role} photo.")
                        continue
                    image_names.append(name)
                if not image_names:
                    warnings.append(f"{rec.title}: no photos available.")
                low = rec.item.market_value_low
                high = rec.item.market_value_high
                start = (rec.price * start_pct / Decimal("100")).quantize(Decimal("0.01"))
                rows.append([
                    lot, _clip(rec.title, 120), rec.description, whatnot_category(rec.item)[1],
                    rec.quantity, _money(start), "",
                    _money(low) if low is not None else "", _money(high) if high is not None else "",
                    rec.specifics.get("Year", ""), rec.specifics.get("Mint Location", ""),
                    rec.specifics.get("Grade", ""), rec.specifics.get("Certification", ""),
                    rec.specifics.get("Certification Number", ""),
                    *[image_names[i] if i < len(image_names) else "" for i in range(3)],
                    rec.sku,
                ])
            zf.writestr("catalog.csv", render_csv(self.HEADERS, rows))
        return ExportArtifact(
            filename="hibid-lot-catalog.zip",
            content_type="application/zip",
            data=zip_buf.getvalue(),
            row_count=len(rows),
            warnings=warnings,
        )


# ---------------------------------------------------------------------------
# Reddit r/pmsforsale
# ---------------------------------------------------------------------------

REDDIT_USERNAME_RE = re.compile(r"^[A-Za-z0-9_-]{3,20}$")

SHIPPING_PRESETS: dict[str, dict[str, str]] = {
    "USPS_PM_INSURED": {
        "label": "USPS Priority Mail, insured",
        "text": "Shipping: USPS Priority Mail, fully insured with tracking. Signature confirmation on orders over $500.",
    },
    "FREE_OVER_100": {
        "label": "Free shipping over $100",
        "text": "Shipping: free USPS Priority Mail (insured) on orders $100+; $5 flat under $100.",
    },
    "BUYER_CHOICE": {
        "label": "Buyer's choice of carrier",
        "text": "Shipping: buyer pays actual cost. USPS, UPS or FedEx - insured with tracking. Ask for a quote to your ZIP.",
    },
    "LOCAL_PICKUP": {
        "label": "Local pickup or shipped",
        "text": "Local pickup welcome; otherwise shipped USPS Priority Mail insured (buyer pays shipping).",
    },
}
PAYMENT_PRESETS: dict[str, dict[str, str]] = {
    "PAYPAL_FF": {"label": "PayPal F&F", "text": "PayPal Friends & Family"},
    "PAYPAL_GS": {"label": "PayPal G&S (+3.5%)", "text": "PayPal Goods & Services (+3.5% fee)"},
    "VENMO": {"label": "Venmo", "text": "Venmo (F&F)"},
    "ZELLE": {"label": "Zelle", "text": "Zelle"},
    "CASHAPP": {"label": "Cash App", "text": "Cash App"},
    "CHECK_MO": {"label": "Check / Money Order", "text": "Check or money order (ships on clearing)"},
}
DEFAULT_SHIPPING_PRESET = "USPS_PM_INSURED"
DEFAULT_PAYMENT_PRESETS = ("PAYPAL_FF", "VENMO", "ZELLE")

_MD_ESCAPE_RE = re.compile(r"([\\`*_~^\[\]<>|])")
_SPOT_ORDER = ("GOLD", "SILVER", "PLATINUM", "PALLADIUM")


def normalize_reddit_username(raw: str) -> str:
    """Strip `u/` / `/u/` prefixes and validate against Reddit's 3-20 char username grammar."""
    name = (raw or "").strip()
    for prefix in ("/u/", "u/", "@"):
        if name.lower().startswith(prefix):
            name = name[len(prefix):]
            break
    if not REDDIT_USERNAME_RE.fullmatch(name):
        raise ValueError("Enter a valid Reddit username (3-20 letters, numbers, '_' or '-').")
    return name


def md_escape(text: str) -> str:
    """Escape Markdown / table-breaking characters in untrusted cell text and collapse newlines."""
    return _MD_ESCAPE_RE.sub(r"\\\1", " ".join((text or "").split()))


def _melt_for(rec: ListingRecord, spots: dict[str, Decimal]) -> Decimal | None:
    item = rec.item
    if item.metal_type == CollectionItem.MetalType.NONE:
        return None
    if item.metal_type in spots and item.fine_troy_oz and item.fine_troy_oz > 0:
        return (item.fine_troy_oz * spots[item.metal_type]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return item.melt_value_unit if item.melt_value_unit and item.melt_value_unit > 0 else None


class RedditPmsforsaleAdapter(ChannelAdapter):
    channel = ch.REDDIT_PMSFORSALE

    def build(self, records: list[ListingRecord], options: dict[str, Any]) -> ExportArtifact:
        username = normalize_reddit_username(str(options.get("username") or ""))
        today: date = options.get("today") or date.today()
        shipping_key = str(options.get("shipping_preset") or DEFAULT_SHIPPING_PRESET)
        if shipping_key not in SHIPPING_PRESETS:
            raise ValueError(f"Unknown shipping preset '{shipping_key}'.")
        payment_keys = list(options.get("payment_presets") or DEFAULT_PAYMENT_PRESETS)
        unknown = [k for k in payment_keys if k not in PAYMENT_PRESETS]
        if unknown:
            raise ValueError(f"Unknown payment preset(s): {', '.join(unknown)}.")
        spots: dict[str, Decimal] = options.get("spot_prices") or {}
        extra_notes = " ".join(str(options.get("notes") or "").split())[:500]

        lines: list[str] = [
            f"**Timestamp:** u/{username} - {today.isoformat()}",
            "",
        ]
        spot_bits = [f"{m.title()} ${spots[m]:,.2f}/ozt" for m in _SPOT_ORDER if m in spots]
        if spot_bits:
            lines += [f"**Spot reference ({today.isoformat()}):** " + " | ".join(spot_bits), ""]
        lines += [
            "| # | Item | Qty | Price (ea) | Melt (ea) | Over melt | Cert |",
            "|--:|:--|--:|--:|--:|--:|:--|",
        ]
        total = Decimal("0")
        for idx, rec in enumerate(records, start=1):
            melt = _melt_for(rec, spots)
            over = ""
            if melt and melt > 0:
                over = f"{((rec.price - melt) / melt * 100):+.1f}%"
            cert = ""
            if rec.specifics.get("Certification", "Uncertified") != "Uncertified":
                cert = f"{rec.specifics['Certification']} {rec.specifics.get('Certification Number', '')}".strip()
            lines.append(
                f"| {idx} | {md_escape(rec.title)} | {rec.quantity} | ${_money(rec.price)} | "
                f"{('$' + _money(melt)) if melt is not None else '-'} | {over or '-'} | {md_escape(cert) or '-'} |"
            )
            total += rec.price * rec.quantity
        lines += [
            "",
            f"**Total if all taken:** ${_money(total)}",
            "",
            SHIPPING_PRESETS[shipping_key]["text"],
            "",
            "Payment: " + ", ".join(PAYMENT_PRESETS[k]["text"] for k in payment_keys) + ".",
        ]
        if extra_notes:
            lines += ["", md_escape(extra_notes)]
        lines += ["", f"*Timestamp photo attached - u/{username} {today.isoformat()}. Comment first, then PM.*"]
        markdown = "\n".join(lines) + "\n"
        post_title = f"[USA] [H] {len(records)} item{'s' if len(records) != 1 else ''} - bullion & numismatics [W] PayPal, Venmo, Zelle"
        return ExportArtifact(
            filename="pmsforsale-post.md",
            content_type="text/markdown",
            data=markdown.encode("utf-8"),
            row_count=len(records),
            extra={"markdown": markdown, "post_title": post_title, "username": username,
                   "date": today.isoformat(), "total": _money(total)},
        )


FILE_ADAPTERS: dict[str, type[ChannelAdapter]] = {
    ch.WHATNOT_CSV: WhatnotCsvAdapter,
    ch.EBAY_CSV: EbayCsvAdapter,
    ch.HIBID_ZIP: HiBidZipAdapter,
    ch.REDDIT_PMSFORSALE: RedditPmsforsaleAdapter,
}
