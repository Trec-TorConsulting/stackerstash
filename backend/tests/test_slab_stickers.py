import pytest

from apps.accounts.models import Workspace
from apps.catalog.models import CollectionItem
from apps.catalog.reference_data.slab_stickers import (
    get_slab_sticker_info,
    load_slab_sticker_catalog,
    normalize_slab_stickers,
)


def test_slab_sticker_catalog_contains_expected_services():
    catalog = load_slab_sticker_catalog()
    expected = {
        "CAC",
        "CMQ",
        "EAGLE_EYE",
        "QA_CHECK",
        "MAC",
        "MBA",
        "FANATICS_EYE_APPEAL",
        "FANATICS_AUTHENTIC",
        "GOLDIN",
    }
    assert expected.issubset(set(catalog.keys()))
    cac = get_slab_sticker_info("CAC")
    assert cac is not None
    assert cac["market_impact"] == "HIGH"
    assert cac["comp_qualifiers"]["GOLD"] == "CAC Gold"


def test_normalize_slab_stickers_synchronizes_cac_sticker():
    stickers, cac = normalize_slab_stickers(
        [
            {"service": "CAC", "tier": "GOLD", "source": "OCR", "confidence": 0.92},
            {"service": "EAGLE_EYE", "tier": "STANDARD", "source": "OCR", "confidence": 0.88},
        ]
    )
    assert cac == "GOLD"
    assert [s["service"] for s in stickers] == ["CAC", "EAGLE_EYE"]
    assert stickers[0]["comp_qualifier"] == "CAC Gold"

    stickers_from_cac, cac2 = normalize_slab_stickers(None, cac_sticker="GREEN")
    assert cac2 == "GREEN"
    assert len(stickers_from_cac) == 1
    assert stickers_from_cac[0]["service"] == "CAC"
    assert stickers_from_cac[0]["tier"] == "GREEN"


@pytest.mark.django_db
def test_collection_item_slab_stickers_persists(user_a):
    _, ws, _ = user_a
    item = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.SLAB,
        title="1909-S VDB Lincoln Cent",
        grading_service=CollectionItem.GradingService.PCGS,
        grade="MS65RD",
        cac_sticker=CollectionItem.CacSticker.GREEN,
        slab_stickers=[
            {"service": "CAC", "tier": "GREEN", "source": "OCR", "confidence": 0.95},
            {"service": "EAGLE_EYE", "tier": "STANDARD", "source": "OCR", "confidence": 0.90},
        ],
    )
    item.refresh_from_db()
    assert item.cac_sticker == "GREEN"
    assert len(item.slab_stickers) == 2
    assert item.slab_stickers[1]["service"] == "EAGLE_EYE"


def test_detect_slab_stickers_ocr_and_cv_border():
    import io
    from PIL import Image, ImageDraw
    from apps.vision.stickers import detect_slab_stickers

    stickers, cac = detect_slab_stickers("PCGS MS65 CMQ-X EAGLE EYE QA GOLD")
    services = {s["service"] for s in stickers}
    assert {"CMQ", "EAGLE_EYE", "QA_CHECK"}.issubset(services)
    assert cac == "NONE"

    # Synthetic slab image with a green CAC oval sticker on the top-left border
    img = Image.new("RGB", (400, 500), (240, 240, 240))
    draw = ImageDraw.Draw(img)
    draw.ellipse((20, 40, 60, 70), fill=(20, 170, 50))
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    cv_stickers, cv_cac = detect_slab_stickers(
        "PCGS MS65",
        images=[(buf.getvalue(), "image/png")],
        grading_service="PCGS",
        category="SLAB",
    )
    assert cv_cac == "GREEN"
    assert cv_stickers[0]["source"] == "CV"


def test_build_comp_search_query_includes_stickers_variety_and_details():
    from apps.valuation.services import build_comp_search_query

    item = CollectionItem(
        category=CollectionItem.Category.SLAB,
        title="Morgan Dollar",
        year="1921",
        mint_mark="D",
        grade="UNC Details",
        is_details_grade=True,
        details_reason=CollectionItem.DetailsReason.CLEANED,
        variety="VAM-14",
        cac_sticker=CollectionItem.CacSticker.GOLD,
        slab_stickers=[
            {"service": "CAC", "tier": "GOLD"},
            {"service": "EAGLE_EYE", "tier": "STANDARD"},
        ],
    )
    q = build_comp_search_query(item)
    assert "1921" in q
    assert "D" in q
    assert "VAM-14" in q
    assert "Cleaned" in q
    assert "CAC Gold" in q
    assert "Eagle Eye" in q
