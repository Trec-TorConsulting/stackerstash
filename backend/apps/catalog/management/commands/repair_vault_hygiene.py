import re
from decimal import Decimal
from typing import Any

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.catalog.image_processing import (
    _ocr_coin_orientation_scores,
    generate_image_thumbnail,
    process_item_image,
    rotate_item_image,
)
from apps.catalog.image_variants import (
    apply_variants,
    delete_variant_files,
    variant_storage_names,
)
from apps.catalog.models import CollectionItem, ItemPhoto
from apps.valuation.services import get_latest_spot_map

PCGS_DOT_CERT_RE = re.compile(r"^(\d{4,10})\.(\d{2})$")


def _parse_year_int(year_raw: str) -> int | None:
    m = re.search(r"\b(1[789]\d{2}|20\d{2})\b", str(year_raw or ""))
    return int(m.group(1)) if m else None


def normalize_item_metadata(item: CollectionItem, spot_map: dict[str, Decimal]) -> list[str]:
    """Apply canonical metal, fine weight, denomination, grade, and cert fixes. Returns change notes."""
    changes: list[str] = []
    title = (item.title or "").strip()
    title_low = title.lower()
    denom_low = (item.denomination or "").strip().lower()
    yr = _parse_year_int(item.year)
    old_melt = item.melt_value_unit

    # 1. Recover real post-slash PCGS cert from serial_number/notes if cert_number holds the spec prefix
    from apps.catalog.canonical_identity import strip_redundant_structured_notes

    if not (getattr(item, "slab_designation", "") or "").strip() and isinstance(item.attributes, dict):
        attr_desig = str(item.attributes.get("slab_designation") or "").strip()[:120]
        if attr_desig:
            item.slab_designation = attr_desig
            changes.append(f"slab_designation:->{attr_desig}")

    if item.notes:
        cleaned_notes = strip_redundant_structured_notes(item.notes)
        if cleaned_notes != item.notes:
            item.notes = cleaned_notes
            changes.append("notes:stripped_redundant_structured_lines")

    if item.grading_service == "PCGS" and item.cert_number:
        m = PCGS_DOT_CERT_RE.match(item.cert_number.strip())
        if m:
            clean_cert, suffix_grade = m.group(1), m.group(2)
            serial = str(getattr(item, "serial_number", "") or "").strip()
            if re.fullmatch(r"\d{7,9}", serial):
                item.cert_number = serial
                changes.append(f"cert:{m.group(0)}->{serial}")
            else:
                item.cert_number = clean_cert
                changes.append(f"cert:{m.group(0)}->{clean_cert}")
            if not (item.grade or "").strip():
                item.grade = f"MS{suffix_grade}"
                changes.append(f"grade:->MS{suffix_grade}")

    # 2. Grade typo fix (GENULNE -> GENUINE)
    if (item.grade or "").strip().upper() == "GENULNE":
        item.grade = "GENUINE"
        changes.append("grade:GENULNE->GENUINE")

    # 3. Denomination fixes
    if "eisenhower dollar" in title_low and denom_low in {"10 cents", "10c", ""}:
        item.denomination = "$1"
        changes.append(f"denom:{denom_low or 'empty'}->$1")
        if item.market_value_unit is not None and item.market_value_unit < Decimal("1.00"):
            item.market_value_unit = Decimal("1.00")
            changes.append("mkt:->1.00")
    if "washington quarter" in title_low and denom_low == "$1":
        item.denomination = "25 Cents"
        if "$1 " in title:
            item.title = title.replace("$1 ", "")
        changes.append("denom:$1->25 Cents")

    # 4. Canonical metal & fine weight corrections
    if "american silver eagle" in title_low and (
        item.metal_type != "SILVER"
        or item.fine_troy_oz is None
        or abs(item.fine_troy_oz - Decimal("0.999000")) > Decimal("0.01")
    ):
        item.metal_type = "SILVER"
        item.purity = Decimal("0.9990")
        item.fine_troy_oz = Decimal("0.999000")
        changes.append("ase:SILVER 0.999oz")
    elif "indian head" in title_low and ("cent" in title_low or denom_low in {"1 cent", "1c"}):
        if item.metal_type == "GOLD" or (item.fine_troy_oz or Decimal("0")) > Decimal("0"):
            item.metal_type = "BRONZE"
            item.fine_troy_oz = Decimal("0")
            changes.append("indian_head:BRONZE 0oz")
    elif "jefferson nickel" in title_low and yr is not None:
        is_war = yr in (1942, 1943, 1944, 1945) and "war" in title_low
        if not is_war and (item.metal_type == "SILVER" or (item.fine_troy_oz or Decimal("0")) > Decimal("0")):
            item.metal_type = "NICKEL"
            item.fine_troy_oz = Decimal("0")
            changes.append("jefferson_nickel:NICKEL 0oz")
    elif "roosevelt dime" in title_low and yr is not None and yr <= 1964:
        if item.metal_type != "SILVER" or (item.fine_troy_oz or Decimal("0")) == Decimal("0"):
            item.metal_type = "SILVER"
            item.purity = Decimal("0.9000")
            item.fine_troy_oz = Decimal("0.072340")
            changes.append("silver_dime:SILVER 0.07234oz")
    elif "25 cents silver" in title_low and (item.fine_troy_oz or Decimal("0")) == Decimal("0"):
        item.metal_type = "SILVER"
        item.purity = Decimal("0.9000")
        item.fine_troy_oz = Decimal("0.180848")
        changes.append("silver_quarter:SILVER 0.180848oz")
    elif "morgan dollar" in title_low and item.fine_troy_oz != Decimal("0.773440"):
        item.metal_type = "SILVER"
        item.purity = Decimal("0.9000")
        item.fine_troy_oz = Decimal("0.773440")
        changes.append("morgan:SILVER 0.77344oz")
    elif "kennedy 50c" in title_low and yr is not None and yr >= 1971 and "silver" not in title_low:
        if (item.fine_troy_oz or Decimal("0")) >= Decimal("0.5"):
            item.metal_type = "CLAD"
            item.fine_troy_oz = Decimal("0")
            changes.append("kennedy_clad:CLAD 0oz")
    elif "washington quarter" in title_low and yr is not None and yr >= 1965 and "silver" not in title_low:
        if item.metal_type == "BRASS" or (item.fine_troy_oz or Decimal("0")) > Decimal("0"):
            item.metal_type = "CLAD"
            item.fine_troy_oz = Decimal("0")
            changes.append("quarter_clad:CLAD 0oz")
    elif "1/500" in denom_low and "au" in title_low and (item.fine_troy_oz or Decimal("0")) == Decimal("0"):
        item.metal_type = "GOLD"
        item.purity = Decimal("0.9999")
        item.fine_troy_oz = Decimal("0.002000")
        changes.append("fractional_au:GOLD 0.002oz")

    # Recompute melt_value_unit when metal/weight changed
    if changes:
        oz = item.fine_troy_oz or Decimal("0")
        spot = spot_map.get((item.metal_type or "").upper(), Decimal("0"))
        new_melt = (oz * spot).quantize(Decimal("0.01")) if oz > 0 and spot > 0 else Decimal("0.00")
        if item.melt_value_unit != new_melt:
            item.melt_value_unit = new_melt
            changes.append(f"melt:{old_melt}->{new_melt}")
            # If market_value_unit was pinned to the erroneous melt value, update it too
            if old_melt is not None and item.market_value_unit == old_melt:
                item.market_value_unit = new_melt
                changes.append(f"mkt_unpin->{new_melt}")

    return changes


def _needs_180_upright_flip(raw_bytes: bytes) -> bool:
    """Return True if OCR scores 180-deg rotation strictly higher than 0-deg on a slab."""
    try:
        from PIL import Image
        import io

        with Image.open(io.BytesIO(raw_bytes)) as im:
            scores = _ocr_coin_orientation_scores(im)
        if not scores:
            return False
        s0 = scores.get(0, 0.0)
        s180 = scores.get(180, 0.0)
        return s180 > s0 + 15.0 and s180 >= max(scores.get(90, 0.0), scores.get(270, 0.0))
    except Exception:
        return False


class Command(BaseCommand):
    help = "Idempotently re-crop/orient uncropped slab photos and normalize erroneous vault metadata."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--workspace", type=str, required=True, help="Workspace UUID")
        parser.add_argument("--apply", action="store_true", help="Persist changes (default: dry-run)")

    def handle(self, *args: Any, **options: Any) -> None:
        ws_id = options["workspace"]
        apply_changes = bool(options["apply"])
        spot_raw = get_latest_spot_map() or {}
        spot_map = {k.upper(): Decimal(str(v)) for k, v in spot_raw.items() if v}

        items = CollectionItem.objects.filter(workspace_id=ws_id).order_by("-created_at")
        photo_fixes = 0
        meta_fixes = 0

        for item in items:
            # Photo hygiene
            for photo in item.photos.all().order_by("sort_order", "created_at"):
                w = photo.width or 0
                h = photo.height or 0
                is_slab = item.category == "SLAB"
                needs_crop = max(w, h) >= 1400 or (is_slab and w > h and w >= 700)
                if not needs_crop or not photo.image:
                    continue
                try:
                    with photo.image.open("rb") as f:
                        raw_bytes = f.read()
                except Exception:
                    continue
                try:
                    proc_bytes, nw, nh, ext = process_item_image(
                        raw_bytes,
                        clean_cutout=True,
                        enhance=True,
                        shape_hint="slab" if is_slab else None,
                        auto_crop=True,
                    )
                    if is_slab and _needs_180_upright_flip(proc_bytes):
                        proc_bytes, nw, nh, ext = rotate_item_image(proc_bytes, degrees=180)
                    # Only replace if dimensions actually shrank (cropped) or rotated to portrait
                    improved = (nw * nh < w * h * 0.85) or (is_slab and w > h and nh > nw)
                    if not improved:
                        continue
                    photo_fixes += 1
                    self.stdout.write(
                        f"PHOTO [{item.id}] {item.title} {photo.label}: {w}x{h} -> {nw}x{nh} ({'APPLY' if apply_changes else 'DRY'})"
                    )
                    if apply_changes:
                        with transaction.atomic():
                            old_variants = variant_storage_names(photo)
                            if not photo.original_image:
                                photo.original_image.save(
                                    f"orig-{photo.label.lower()}.png",
                                    ContentFile(raw_bytes),
                                    save=False,
                                )
                            photo.image.save(
                                f"photo-{photo.label.lower()}.{ext}",
                                ContentFile(proc_bytes),
                                save=False,
                            )
                            photo.width = nw
                            photo.height = nh
                            try:
                                tb, _, _, text = generate_image_thumbnail(proc_bytes)
                                photo.thumbnail.save(
                                    f"thumb-{photo.label.lower()}.{text}",
                                    ContentFile(tb),
                                    save=False,
                                )
                            except Exception:
                                pass
                            apply_variants(photo, proc_bytes)
                            photo.save()
                            if old_variants:
                                delete_variant_files(photo.image.storage, old_variants)
                except Exception as exc:
                    self.stderr.write(f"PHOTO ERR [{item.id}] {photo.label}: {exc}")

            # Metadata hygiene
            changes = normalize_item_metadata(item, spot_map)
            if changes:
                meta_fixes += 1
                self.stdout.write(
                    f"META [{item.id}] {item.title}: {', '.join(changes)} ({'APPLY' if apply_changes else 'DRY'})"
                )
                if apply_changes:
                    item.save()

        self.stdout.write(
            self.style.SUCCESS(
                f"Done ({'APPLIED' if apply_changes else 'DRY-RUN'}): {photo_fixes} photos, {meta_fixes} items updated."
            )
        )
