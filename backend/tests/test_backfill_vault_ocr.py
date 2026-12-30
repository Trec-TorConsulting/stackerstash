import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from PIL import Image, ImageDraw

from apps.catalog.management.commands.backfill_vault_ocr import backfill_item_from_ocr
from apps.catalog.models import CollectionItem, ItemPhoto
from apps.vision import ocr as ocr_mod


@pytest.mark.django_db
def test_backfill_vault_ocr_updates_unlocked_and_respects_user_locks(user_a, monkeypatch):
    _, ws, _ = user_a

    # Build a synthetic slab front image with a green CAC oval on the border
    img = Image.new("RGB", (400, 500), (240, 240, 240))
    draw = ImageDraw.Draw(img)
    draw.ellipse((20, 40, 60, 70), fill=(20, 170, 50))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    png_bytes = buf.getvalue()

    item = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.SLAB,
        title="1921-D Morgan Dollar",
        grading_service=CollectionItem.GradingService.PCGS,
        grade="UNC Details",
        specs_provenance={"variety": "USER"},
    )
    ItemPhoto.objects.create(
        workspace=ws,
        item=item,
        image=SimpleUploadedFile("slab.png", png_bytes, content_type="image/png"),
        is_primary=True,
    )

    monkeypatch.setattr(
        "apps.catalog.management.commands.backfill_vault_ocr.extract_text_from_images",
        lambda imgs: "PCGS 1921-D MORGAN $1 UNC DETAILS CLEANED VAM-14",
    )
    monkeypatch.setattr(
        "apps.catalog.management.commands.backfill_vault_ocr.extract_barcode_payloads",
        lambda imgs, context_hint="": {},
    )

    # Dry-run must not persist
    dry_res = backfill_item_from_ocr(item, dry_run=True)
    assert dry_res["status"] == "updated"
    item.refresh_from_db()
    assert item.mint_mark == ""
    assert item.cac_sticker == "NONE"

    # Live run updates unlocked fields, skips USER-locked 'variety'
    call_command("backfill_vault_ocr", item_id=str(item.id))
    item.refresh_from_db()
    assert item.mint_mark == "D"
    assert item.is_details_grade is True
    assert item.details_reason == "CLEANED"
    assert item.variety == ""  # USER-locked
    assert item.cac_sticker == "GREEN"
    assert any(s["service"] == "CAC" for s in item.slab_stickers)
    assert item.specs_provenance["mint_mark"] == "OCR"
