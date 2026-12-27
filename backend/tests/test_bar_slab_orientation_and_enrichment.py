"""Tests for bar orientation, slab cropping/sharpness fixes, image cleanup v2, and corpus enrichment."""

from __future__ import annotations

import io
from decimal import Decimal

import numpy as np
from django.core.files.base import ContentFile
from PIL import Image, ImageDraw

from apps.catalog.hydration import enrich_item_from_new_corpus_fields
from apps.catalog.image_cleanup import (
    IMAGE_CLEANUP_PIPELINE_VERSION,
    _photo_shape_hint,
    evaluate_and_clean_photo,
)
from apps.catalog.image_processing import (
    _is_tight_slab_cutout,
    _orient_bar_content_upright,
    _orient_rect_content_upright,
    ensure_content_upright,
)
from apps.catalog.models import CollectionItem, ItemPhoto


def _make_bright_bottom_bar() -> Image.Image:
    """Metallic bar whose bottom half is brighter than top (specular glare)."""
    im = Image.new("RGB", (240, 420), (80, 82, 86))
    draw = ImageDraw.Draw(im)
    draw.rectangle((0, 220, 240, 420), fill=(225, 228, 232))
    return im


def test_bar_never_flips_on_luminance_glare(monkeypatch):
    monkeypatch.setattr(
        "apps.catalog.image_processing._ocr_bar_orientation_scores",
        lambda _img: None,
    )
    bar = _make_bright_bottom_bar()
    out = _orient_rect_content_upright(bar, shape_hint="bar")
    assert out.size == bar.size
    # Top row must remain dark (80), proving NO 180-degree luminance flip occurred.
    assert np.asarray(out.convert("L"))[10, 120] < 120

    out2 = ensure_content_upright(bar, shape_hint="bar")
    assert np.asarray(out2.convert("L"))[10, 120] < 120


def test_bar_rotates_upright_only_on_confident_ocr(monkeypatch):
    bar = _make_bright_bottom_bar()
    # Strong 180° OCR score -> rotates 180°
    monkeypatch.setattr(
        "apps.catalog.image_processing._ocr_bar_orientation_scores",
        lambda _img: {0: (1.0, 1, 3), 90: (0.0, 0, 0), 180: (18.5, 3, 14), 270: (0.5, 0, 0)},
    )
    rotated = _orient_bar_content_upright(bar)
    # After 180° rotation, the bright bottom becomes the bright top.
    assert np.asarray(rotated.convert("L"))[10, 120] > 200

    # Blank / low-text bar stays untouched
    monkeypatch.setattr(
        "apps.catalog.image_processing._ocr_bar_orientation_scores",
        lambda _img: {0: (0.0, 0, 0), 90: (0.5, 1, 2), 180: (1.2, 1, 3), 270: (0.0, 0, 0)},
    )
    untouched = _orient_bar_content_upright(bar)
    assert np.asarray(untouched.convert("L"))[10, 120] < 120


def test_is_tight_slab_cutout_rejects_dark_bordered_phone_portrait():
    # 600x1000 portrait (aspect 0.60) surrounded by a dark desk mat
    im = Image.new("RGBA", (600, 1000), (18, 20, 22, 255))
    draw = ImageDraw.Draw(im)
    draw.rectangle((140, 200, 460, 740), fill=(210, 212, 218, 255))
    assert _is_tight_slab_cutout(im) is False


def test_image_cleanup_v2_shape_hints_and_180_detection(db, monkeypatch, user_a):
    assert IMAGE_CLEANUP_PIPELINE_VERSION >= 2
    _user, ws, _tok = user_a
    bar_item = CollectionItem.objects.create(workspace=ws, category="BAR", title="1000g Titanium Bar")
    round_item = CollectionItem.objects.create(workspace=ws, category="ROUND", title="1 oz Silver Round")
    assert _photo_shape_hint(ItemPhoto(item=bar_item, label="OBVERSE")) == "bar"
    assert _photo_shape_hint(ItemPhoto(item=round_item, label="OBVERSE")) == "coin"

    # Build a bar photo with bright bottom & mock 180° OCR rotation
    im = _make_bright_bottom_bar()
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    photo = ItemPhoto.objects.create(
        workspace=ws,
        item=bar_item,
        label="OBVERSE",
        width=im.width,
        height=im.height,
    )
    photo.image.save("bar_test.png", ContentFile(buf.getvalue()), save=True)

    monkeypatch.setattr(
        "apps.catalog.image_processing._ocr_bar_orientation_scores",
        lambda _img: {0: (0.0, 0, 0), 90: (0.0, 0, 0), 180: (20.0, 3, 15), 270: (0.0, 0, 0)},
    )
    res = evaluate_and_clean_photo(photo, dry_run=False)
    assert res["cleaned"] is True
    photo.refresh_from_db()
    assert photo.cleanup_pipeline_version == IMAGE_CLEANUP_PIPELINE_VERSION
    assert bool(photo.original_image) is True


def test_enrich_item_from_new_corpus_fields_all_asset_classes(db, user_a):
    _user, ws, _tok = user_a

    # 1. Coin / Slab with 1-char mint_or_refiner & CAC MS70
    slab = CollectionItem.objects.create(
        workspace=ws,
        category="SLAB",
        title="2025 American Silver Eagle",
        series="American Silver Eagle",
        year="2025",
        mint_or_refiner="W",
        metal_type="SILVER",
        weight_value=Decimal("1.0"),
        weight_unit="OZ_T",
        purity=Decimal("0.999"),
        grading_service="CACG",
        cert_number="327195330408",
        grade="MS70",
    )
    r_slab = enrich_item_from_new_corpus_fields(slab, save=True)
    assert r_slab["updated_fields"]
    slab.refresh_from_db()
    assert slab.mint_mark == "W"
    assert slab.mint_or_refiner == "U.S. Mint"
    assert slab.specific_gravity_target is not None
    assert slab.magnetic_response == "NON_MAGNETIC"
    assert slab.slab_generation == "CACG_MODERN"

    # 2. Bullion Bar (Valcambi sealed assay)
    bar = CollectionItem.objects.create(
        workspace=ws,
        category="BAR",
        title="Valcambi 0.5g Gold Bar in Assay Card",
        metal_type="GOLD",
        weight_value=Decimal("0.5"),
        weight_unit="G",
        gross_weight_grams=Decimal("0.5"),
    )
    enrich_item_from_new_corpus_fields(bar, save=True)
    bar.refresh_from_db()
    assert bar.refiner_id == "valcambi"
    assert bar.refiner_accreditation == "LBMA_GD"
    assert bar.is_sealed_assay is True
    assert bar.specific_gravity_target == Decimal("19.320")

    # 3. Paper Star Note
    note = CollectionItem.objects.create(
        workspace=ws,
        category="PAPER",
        title="1957-B $1 Silver Certificate Star Note",
        year="1957",
        serial_number="*12345678A",
    )
    enrich_item_from_new_corpus_fields(note, save=True)
    note.refresh_from_db()
    assert note.seal_color == "BLUE"
    assert note.series_year == "1957"
    assert note.is_star_note is True

    # 4. Trading Card
    card = CollectionItem.objects.create(
        workspace=ws,
        category="CARD",
        title="2024 Topps Jalen Hurts #167 Philadelphia Eagles",
        year="2024",
    )
    enrich_item_from_new_corpus_fields(card, save=True)
    card.refresh_from_db()
    assert card.card_game == "FOOTBALL"
    assert card.card_number == "167"
    assert card.set_name == "2024 Topps"

    # 5. Locked item is untouched
    locked = CollectionItem.objects.create(
        workspace=ws,
        category="BAR",
        title="Valcambi 1g Gold Bar",
        is_locked=True,
    )
    r_lock = enrich_item_from_new_corpus_fields(locked, save=True)
    assert r_lock["updated_fields"] == []
    locked.refresh_from_db()
    assert locked.refiner_id == ""
