from decimal import Decimal
import io
import pytest
from PIL import Image, ImageDraw

from apps.catalog.image_processing import _detect_slab_rails_bounds
from apps.catalog.management.commands.repair_vault_hygiene import normalize_item_metadata
from apps.catalog.models import CollectionItem


def test_detect_slab_rails_bounds_with_peripheral_clutter():
    """Centered slab surrounded by noisy peripheral clutter is still detected via ROI fallback."""
    img = Image.new("RGB", (600, 800), (20, 22, 26))
    draw = ImageDraw.Draw(img)
    # Noisy keyboard-like rectangles along bottom and right edge
    for x in range(20, 580, 40):
        draw.rectangle((x, 700, x + 28, 780), fill=(210, 210, 215))
    for y in range(20, 760, 30):
        draw.line((550, y, 595, y + 18), fill=(180, 180, 190), width=3)
    # Centered portrait slab (200..400 x 220..500 -> 200x280, ratio ~0.71)
    draw.rectangle((200, 220, 400, 500), outline=(225, 228, 235), fill=(70, 75, 85), width=4)
    draw.rectangle((215, 235, 385, 305), fill=(240, 240, 245))
    draw.ellipse((240, 330, 360, 450), fill=(195, 195, 200))

    bounds = _detect_slab_rails_bounds(img)
    assert bounds is not None
    x0, y0, x1, y1 = bounds
    assert 170 <= x0 <= 230
    assert 190 <= y0 <= 250
    assert 370 <= x1 <= 430
    assert 470 <= y1 <= 530


@pytest.mark.django_db
def test_normalize_item_metadata_fixes_cert_metal_and_denom():
    spot = {"SILVER": Decimal("40.00"), "GOLD": Decimal("3500.00")}

    nickel = CollectionItem(
        title="1980-S Jefferson Nickel",
        category="SLAB",
        year="1980",
        denomination="5C",
        grading_service="PCGS",
        cert_number="49408280.69",
        grade="",
        metal_type="SILVER",
        fine_troy_oz=Decimal("2.276367"),
        melt_value_unit=Decimal("91.05"),
        market_value_unit=Decimal("91.05"),
    )
    changes = normalize_item_metadata(nickel, spot)
    assert nickel.cert_number == "49408280"
    assert nickel.grade == "MS69"
    assert nickel.metal_type == "NICKEL"
    assert nickel.fine_troy_oz == Decimal("0")
    assert nickel.melt_value_unit == Decimal("0.00")
    assert nickel.market_value_unit == Decimal("0.00")
    assert changes

    ase = CollectionItem(
        title="American Silver Eagle",
        category="SLAB",
        year="2005",
        denomination="$1",
        metal_type="SILVER",
        fine_troy_oz=Decimal("0.009990"),
        melt_value_unit=Decimal("0.40"),
    )
    normalize_item_metadata(ase, spot)
    assert ase.fine_troy_oz == Decimal("0.999000")
    assert ase.melt_value_unit == Decimal("39.96")

    ike = CollectionItem(
        title="1971-S Eisenhower Dollar",
        category="SLAB",
        year="1971",
        denomination="10 cents",
        market_value_unit=Decimal("0.15"),
    )
    normalize_item_metadata(ike, spot)
    assert ike.denomination == "$1"
    assert ike.market_value_unit == Decimal("1.00")


@pytest.mark.django_db
def test_repair_vault_hygiene_strips_redundant_notes_and_backfills_slab_designation(user_a):
    _, ws, _ = user_a
    item = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.SLAB,
        title="2021 American Silver Eagle",
        series="American Silver Eagle",
        grading_service=CollectionItem.GradingService.PCGS,
        grade="MS69",
        cert_number="47336502",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("1.0"),
        weight_unit=CollectionItem.WeightUnit.OZ_T,
        purity=Decimal("0.999000"),
        attributes={"slab_designation": "First Strike"},
        notes=(
            "Series: American Silver Eagle\n"
            "Grade: MS69\n"
            "Mint: U.S. Mint\n"
            "Country: United States\n"
            "Cert: 47336502\n"
            "Bought at local coin show"
        ),
    )

    changes = normalize_item_metadata(item, {"SILVER": Decimal("43.00")})
    assert "slab_designation:->First Strike" in changes
    assert "notes:stripped_redundant_structured_lines" in changes
    assert item.slab_designation == "First Strike"
    assert item.notes == "Bought at local coin show"
