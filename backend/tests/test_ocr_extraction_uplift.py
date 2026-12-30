import io
from PIL import Image

from apps.vision import ocr
from apps.vision.identify_merge import merge_identify_faces
from apps.vision.services import _merge_ocr_hints_into_parsed


def test_parse_slab_grade_surface_modifiers_variety_and_error():
    hints = ocr.parse_ocr_numismatic_hints(
        "PCGS MS65RD 1909-S VDB LINCOLN CENT FS-1102 DDO CAC"
    )
    assert hints["grading_service"] == "PCGS"
    assert hints["mint_mark"] == "S"
    assert hints["color_designation"] == "RD"
    assert hints["variety"] == "FS-1102"
    assert hints["cac_sticker"] == "GREEN"
    assert any(s["service"] == "CAC" for s in hints["slab_stickers"])

    details = ocr.parse_ocr_numismatic_hints(
        "NGC 1921-D MORGAN $1 UNC DETAILS CLEANED VAM-14 OFF-CENTER MINT ERROR"
    )
    assert details["grading_service"] == "NGC"
    assert details["mint_mark"] == "D"
    assert details["is_details_grade"] is True
    assert details["details_reason"] == "CLEANED"
    assert "CLEANED" in details["surface_problems"]
    assert details["variety"] == "VAM-14"
    assert details["error_type"] == "Off-Center"

    dmpl = ocr.parse_ocr_numismatic_hints("PCGS 1881-S MORGAN $1 MS64 DMPL")
    assert dmpl["strike_designation"] == "DMPL"


def test_parse_banknote_friedberg_pick_and_coa_mintage():
    note = ocr.parse_ocr_numismatic_hints(
        "PMG 66 EPQ Fr. 1900-B Pick# 420a FEDERAL RESERVE NOTE A12345678* SERIES 1935E"
    )
    assert note["category"] == "SLAB"
    assert note["grading_service"] == "PMG"
    assert note["friedberg_number"] == "Fr. 1900-B"
    assert note["pick_number"] == "P-420A"
    assert note["serial_number"] == "A12345678*"

    coa = ocr.parse_ocr_numismatic_hints(
        "CERTIFICATE OF AUTHENTICITY\n1 oz Fine Silver\nMintage: 2,500\n#142/2500"
    )
    assert coa["mintage"] == 2500
    assert coa["serial_number"] == "142/2500"
    assert coa["card_number"] == ""


def test_parse_trading_card_alphanumeric_and_edition():
    card = ocr.parse_ocr_numismatic_hints(
        "PSA 10 GEM MT POKEMON SVI SWSH039 1ST EDITION SECRET RARE 210 HP"
    )
    assert card["category"] == "CARD"
    assert card["card_number"] == "SWSH039"
    assert card["set_code"] == "SVI"
    assert card["card_edition"] == "1st Edition"
    assert card["rarity"] == "Secret Rare"


def test_extract_text_runs_slab_crop_even_with_year_and_clahe_for_geiger(monkeypatch):
    buf = io.BytesIO()
    Image.new("RGB", (600, 800), (220, 220, 220)).save(buf, format="JPEG")
    img_bytes = buf.getvalue()

    calls = {"full": 0, "slab": 0, "clahe": 0}

    def fake_slab(b, max_dimension=1600):
        calls["slab"] += 1
        return b

    def fake_clahe(b, max_dimension=1600):
        calls["clahe"] += 1
        return b

    def fake_engine(img_b):
        calls["full"] += 1
        if calls["full"] == 1:
            return ([(None, "PCGS 2021 GEIGER EDELMETALLE", 0.95)], 0.01)
        if calls["slab"] > 0 and calls["clahe"] == 0:
            return ([(None, "MS69 FS", 0.95)], 0.01)
        return ([(None, "A1234567", 0.92)], 0.01)

    monkeypatch.setattr(ocr, "_get_ocr_engine", lambda: fake_engine)
    monkeypatch.setattr(ocr, "_preprocess_slab_label_crop", fake_slab)
    monkeypatch.setattr(ocr, "_preprocess_metal_clahe_for_ocr", fake_clahe)

    text = ocr.extract_text_from_images([(img_bytes, "image/jpeg")])
    assert calls["slab"] == 1
    assert calls["clahe"] == 1
    assert "A1234567" in text
    assert "MS69 FS" in text


def test_merge_preserves_new_ocr_fields():
    parsed = {"title": "1921 Morgan Dollar", "category": "SLAB", "ai_confidence": 0.9}
    hints = {
        "mint_mark": "D",
        "strike_designation": "PL",
        "color_designation": "NONE",
        "is_details_grade": True,
        "details_reason": "CLEANED",
        "surface_problems": ["CLEANED"],
        "variety": "VAM-14",
        "error_type": "Off-Center",
        "mintage": 5000,
        "cac_sticker": "GREEN",
        "slab_stickers": [{"service": "CAC", "tier": "GREEN"}],
    }
    merged = _merge_ocr_hints_into_parsed(parsed, hints)
    assert merged["mint_mark"] == "D"
    assert merged["strike_designation"] == "PL"
    assert merged["details_reason"] == "CLEANED"
    assert merged["variety"] == "VAM-14"
    assert merged["error_type"] == "Off-Center"
    assert merged["mintage"] == 5000
    assert merged["cac_sticker"] == "GREEN"

    face_merge = merge_identify_faces(
        {"title": "1921 Morgan", "cert_number": "12345678", "cac_sticker": "GOLD", "ai_confidence": 0.9},
        {"title": "1921 Morgan", "mint_mark": "D", "ai_confidence": 0.8},
    )
    assert face_merge.merged["cac_sticker"] == "GOLD"
    assert face_merge.merged["mint_mark"] == "D"
