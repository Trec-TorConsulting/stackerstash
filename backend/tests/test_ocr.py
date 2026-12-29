from __future__ import annotations

import io

from PIL import Image

from apps.vision.ocr import (
    _classify_barcode_payload,
    extract_barcode_hint,
    extract_barcode_payloads,
    parse_ocr_numismatic_hints,
)


def test_parse_ocr_numismatic_hints_pcgs_slash_and_goldback():
    pcgs_text = "FIRSTSTRIKE\n2025-P 25C\nPCGS MS65\nJuliette Gordon Low\n979115.65/61829511"
    h1 = parse_ocr_numismatic_hints(pcgs_text)
    assert h1["grading_service"] == "PCGS"
    assert h1["grade"] == "MS65"
    assert h1["cert_number"] == "61829511"
    assert h1["category"] == "SLAB"

    gb_text = "UTAH\nGoldback\n1/4\nNegotiable Instrument\n2023\n24K Gold"
    h2 = parse_ocr_numismatic_hints(gb_text)
    assert h2["category"] == "PAPER"
    assert h2["metal_type"] == "GOLD"
    assert h2["year"] == "2023"


def test_parse_ocr_reduces_pcgs_slash_barcode_hint():
    h = parse_ocr_numismatic_hints("PCGS MS64\n1963-D 25C", barcode_hint="5875.64/53646429")
    assert h["cert_number"] == "53646429"
    assert h["grading_service"] == "PCGS"
    assert h["grade"] == "MS64"


def test_extract_barcode_hint_graceful_on_blank_image():
    img = Image.new("RGB", (120, 120), color=(240, 240, 240))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    assert extract_barcode_hint([(buf.getvalue(), "image/jpeg")]) == ""


def test_parse_ocr_card_hints_without_explicit_franchise_title():
    text = "Charizard\n120 HP\nStage 2\n4/102\n1st Edition\n©1995, 96, 98 Nintendo, Creatures, GAMEFREAK."
    h = parse_ocr_numismatic_hints(text)
    assert h["category"] == "CARD"
    assert h["card_game"] == "Pokémon"
    assert h["card_number"] == "4/102"
    assert h["metal_type"] == "NONE"
    assert h["weight_value"] == 0
    assert h["has_usable_hints"] is True


def test_parse_ocr_sports_card_hints():
    text = "Ken Griffey Jr.\n1989 Upper Deck\nStar Rookie\nRC #1"
    h = parse_ocr_numismatic_hints(text)
    assert h["category"] == "CARD"
    assert "Sports" in h["card_game"]
    assert h["metal_type"] == "NONE"
    assert h["weight_value"] == 0


def test_parse_ocr_bare_cent_line_prefers_circulating_cent():
    """OCR often drops ONE and only returns CENT on the shield reverse."""
    h = parse_ocr_numismatic_hints("2019\nLIBERTY\nUNITED\nPLURIBUS UNUM\nCENT")
    assert h["denomination"] == "1 Cent"
    assert h["metal_type"] == "COPPER"
    assert "Lincoln" in (h.get("series") or "")
    assert parse_ocr_numismatic_hints("FIVE CENTS 2005")["denomination"] == "5 Cents"


def _render_barcode_jpeg(payload: str, fmt_name: str, *, rotate: int = 0) -> bytes:
    import zxingcpp
    from PIL import ImageOps

    fmt = getattr(zxingcpp.BarcodeFormat, fmt_name)
    barcode = zxingcpp.create_barcode(payload, fmt)
    arr = zxingcpp.write_barcode_to_image(barcode, scale=4)
    img = Image.fromarray(arr).convert("RGB")
    img = ImageOps.expand(img, border=32, fill=(255, 255, 255))
    if rotate:
        img = img.rotate(rotate, expand=True, fillcolor=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=95)
    return buf.getvalue()


def test_zxing_1d_pcgs_composite_slab_barcode():
    img_bytes = _render_barcode_jpeg("5875.64/53646429", "Code128")
    meta = extract_barcode_payloads([(img_bytes, "image/jpeg")])
    assert meta["grading_service"] == "PCGS"
    assert meta["cert_number"] == "53646429"
    assert meta["grade"] == "64"
    assert meta["verification_url"] == "https://www.pcgs.com/cert/53646429"
    assert meta["barcode_format"] == "CODE128"
    assert extract_barcode_hint([(img_bytes, "image/jpeg")]) == "53646429"


def test_zxing_rotated_1d_ngc_pmg_slab_barcode():
    img_bytes = _render_barcode_jpeg("1234567-001", "Code128", rotate=90)
    pmg = extract_barcode_payloads([(img_bytes, "image/jpeg")], context_hint="PMG banknote")
    assert pmg["grading_service"] == "PMG"
    assert pmg["cert_number"] == "1234567-001"

    ngc = extract_barcode_payloads([(img_bytes, "image/jpeg")], context_hint="NGC coin")
    assert ngc["grading_service"] == "NGC"
    assert ngc["cert_number"] == "1234567-001"


def test_zxing_1d_itf_slab_barcode():
    img_bytes = _render_barcode_jpeg("87654321", "ITF")
    meta = extract_barcode_payloads([(img_bytes, "image/jpeg")], context_hint="PSA 10")
    assert meta["cert_number"] == "87654321"
    assert meta["grading_service"] == "PSA"
    assert meta["barcode_format"] == "ITF"


def test_zxing_2d_qr_psa_slab_url():
    img_bytes = _render_barcode_jpeg("https://www.psacard.com/cert/11223344", "QRCode")
    meta = extract_barcode_payloads([(img_bytes, "image/jpeg")])
    assert meta["grading_service"] == "PSA"
    assert meta["cert_number"] == "11223344"
    assert meta["barcode_format"] == "QRCODE"


def test_zxing_assay_serial_vs_tag_disambiguation():
    code128 = _render_barcode_jpeg("A1234567", "Code128")
    dm = _render_barcode_jpeg("A1234567", "DataMatrix")

    for img_bytes in (code128, dm):
        assay = extract_barcode_payloads([(img_bytes, "image/jpeg")])
        assert assay["serial_number"] == "A1234567"
        assert assay["cert_number"] == ""
        assert assay["grading_service"] == ""

        tag = extract_barcode_payloads(
            [(img_bytes, "image/jpeg")],
            context_hint="TAG 10 Pokemon Card",
        )
        assert tag["grading_service"] == "TAG"
        assert tag["cert_number"] == "A1234567"


def test_zxing_upca_retail_packaging_barcode_never_pollutes_cert():
    img_bytes = _render_barcode_jpeg("012345678905", "UPCA")
    meta = extract_barcode_payloads([(img_bytes, "image/jpeg")])
    assert meta["product_code"].endswith("012345678905")
    assert meta["cert_number"] == ""
    assert meta["grading_service"] == ""


def test_zxing_allowlisted_coa_qr_url():
    img_bytes = _render_barcode_jpeg("https://www.pamp.com/verify?serial=C012345", "QRCode")
    meta = extract_barcode_payloads([(img_bytes, "image/jpeg")])
    assert meta["coa_url"] == "https://www.pamp.com/verify?serial=C012345"
    assert meta["serial_number"] == "C012345"
    assert meta["cert_number"] == ""


def test_barcode_security_rejects_injection_and_unknown_urls():
    for evil in (
        "../../etc/passwd",
        "https://evil.example.com/pwn?id=12345678",
        "RAW-BARCODE-ABC",
    ):
        qr = _render_barcode_jpeg(evil, "QRCode")
        meta = extract_barcode_payloads([(qr, "image/jpeg")])
        assert meta["cert_number"] == ""
        assert meta["serial_number"] == ""
        assert meta["coa_url"] == ""
        assert _classify_barcode_payload(evil, "QRCODE") == {}


def test_ngc_20_digit_code128_and_opaque_qr_url():
    from apps.catalog.reference_data.cert_patterns import (
        parse_slab_barcode as ref_parse_slab_barcode,
    )
    from apps.vision.barcode_parser import (
        is_valid_cert_number_for_service,
        parse_slab_barcode,
    )

    # Without NGC context, 20-digit numeric barcodes (e.g. SGS third-tier) are ignored.
    assert parse_slab_barcode("83478470008166626027") is None
    assert ref_parse_slab_barcode("83478470008166626027") is None

    # With NGC context, 20-digit Code 128 decodes invoice + 3-digit line.
    parsed_1 = parse_slab_barcode("83478470008166626027", context_hint="NGC coin")
    assert parsed_1 is not None
    assert parsed_1["grading_service"] == "NGC"
    assert parsed_1["cert_number"] == "8166626-027"
    assert parsed_1["barcode_format"] == "NGC_CODE128"
    assert parsed_1["verification_url"] == "https://www.ngccoin.com/certlookup/8166626-027/"

    parsed_2 = parse_slab_barcode("71367369008341810292", context_hint="Numismatic Guaranty Company")
    assert parsed_2 is not None
    assert parsed_2["cert_number"] == "8341810-292"

    # Reference parser stays in sync.
    ref_p = ref_parse_slab_barcode("83478470008166626027", context_hint="NGC")
    assert ref_p is not None and ref_p["cert_number"] == "8166626-027"

    # Reverse opaque QR URL identifies NGC without polluting cert_number.
    qr_url = "https://www.ngccoin.com/certlookup/G47234NRJ8DCMRXD"
    parsed_qr = parse_slab_barcode(qr_url)
    assert parsed_qr is not None
    assert parsed_qr["grading_service"] == "NGC"
    assert parsed_qr["cert_number"] == ""
    assert parsed_qr["barcode_format"] == "URL_OPAQUE"
    assert parsed_qr["verification_url"] == qr_url

    ref_qr = ref_parse_slab_barcode(qr_url)
    assert ref_qr is not None and ref_qr["barcode_format"] == "URL_OPAQUE"

    # Two-image decode propagates NGC from reverse QR to obverse 20-digit Code 128.
    obv = _render_barcode_jpeg("83478470008166626027", "Code128")
    rev = _render_barcode_jpeg(qr_url, "QRCode")
    combined = extract_barcode_payloads([(obv, "image/jpeg"), (rev, "image/jpeg")])
    assert combined["grading_service"] == "NGC"
    assert combined["cert_number"] == "8166626-027"
    assert combined["verification_url"] == "https://www.ngccoin.com/certlookup/8166626-027/"

    # Obverse-only without NGC context does NOT decode a 20-digit barcode as NGC.
    obv_only = extract_barcode_payloads([(obv, "image/jpeg")])
    assert obv_only["cert_number"] == ""

    # NGC/PMG service-specific cert validation rejects 8-digit reverse hologram numbers & OCR garbage.
    assert is_valid_cert_number_for_service("NGC", "8166626-027") is True
    assert is_valid_cert_number_for_service("NGC", "317860-048") is True
    assert is_valid_cert_number_for_service("NGC", "35665973") is False
    assert is_valid_cert_number_for_service("NGC", "91389499") is False
    assert is_valid_cert_number_for_service("NGC", "EA4S9958") is False
    assert is_valid_cert_number_for_service("PMG", "1234567-001") is True
    assert is_valid_cert_number_for_service("PMG", "35665973") is False
    assert is_valid_cert_number_for_service("PCGS", "12345678") is True


def test_parse_ocr_ngc_last_scan_degraded_and_clean():
    degraded = (
        "US MintSet\nPI7OULTRACAMEO\nFIRSTDAY OFISSUE\nNGC\n"
        "INGOD\nLONGC\nNumismaticGuaranty Company\nNGCcoin.com/verify\n35665973"
    )
    h_deg = parse_ocr_numismatic_hints(degraded)
    assert h_deg["grading_service"] == "NGC"
    assert h_deg["cert_number"] == ""
    assert h_deg["country"] == "United States"

    # Bad 8-digit reverse hologram barcode hint must also be dropped for NGC.
    h_deg_bad_hint = parse_ocr_numismatic_hints(degraded, barcode_hint="35665973")
    assert h_deg_bad_hint["cert_number"] == ""

    clean = (
        "OfficialuSMintSet\n2024SClad50C\nFirstDayofIssue\n10-CoinCladProofSet\n"
        "PF7OULTRACAMEO\n8166626-027\nFIRST DAY OFISSUE\nCONGC\nINGOD\nWE TRUST\n"
        "NGC\nNumismatic Guaranty Company\nNGCcoin.com/verify\n35665973\nPNG"
    )
    h_clean = parse_ocr_numismatic_hints(clean)
    assert h_clean["grading_service"] == "NGC"
    assert h_clean["cert_number"] == "8166626-027"
    assert h_clean["year"] == "2024"
    assert h_clean["mint_mark"] == "S"
    assert h_clean["denomination"] == "50 Cents"
    assert h_clean["grade"] == "PF 70 ULTRA CAMEO"
    assert h_clean["slab_designation"] == "Ultra Cameo"
    assert h_clean["country"] == "United States"

    # 6-digit NGC cert and dot-for-hyphen OCR error.
    assert parse_ocr_numismatic_hints("NGC MS65 317860-048")["cert_number"] == "317860-048"
    assert parse_ocr_numismatic_hints("NGC MS69 9019655.186")["cert_number"] == "9019655-186"


def test_ngc_cert_validation_edge_cases_and_cameo_variants():
    from apps.vision.barcode_parser import is_valid_cert_number_for_service

    assert is_valid_cert_number_for_service("PCGS", "") is False
    assert is_valid_cert_number_for_service("PCGS", "bad/cert!") is False

    # Slabbed cameo variants (with grading service)
    assert parse_ocr_numismatic_hints("NGC PF70DEEPCAMEO 8166626-027")["slab_designation"] == "Deep Cameo"
    assert parse_ocr_numismatic_hints("NGC PF70 ULTRA CAMEO 8166626-027")["slab_designation"] == "Ultra Cameo"
    assert parse_ocr_numismatic_hints("NGC PF70 DEEP CAMEO 8166626-027")["slab_designation"] == "Deep Cameo"
    assert parse_ocr_numismatic_hints("NGC PF69 CAMEO 8166626-027")["slab_designation"] == "Cameo"

    # Raw (no grading service) cameo variants
    assert parse_ocr_numismatic_hints("PF70ULTRACAMEO")["slab_designation"] == "Ultra Cameo"
    assert parse_ocr_numismatic_hints("PF70DEEPCAMEO")["slab_designation"] == "Deep Cameo"
    assert parse_ocr_numismatic_hints("PF70 ULTRA CAMEO")["slab_designation"] == "Ultra Cameo"
    assert parse_ocr_numismatic_hints("PF70 DEEP CAMEO")["slab_designation"] == "Deep Cameo"
    assert parse_ocr_numismatic_hints("PF69 CAMEO")["slab_designation"] == "Cameo"


def test_slab_label_crop_preprocess_and_conditional_ocr_pass():
    import time
    from unittest.mock import patch

    from apps.vision.ocr import _preprocess_slab_label_crop, extract_text_from_images

    def _png_bytes(w: int, h: int) -> bytes:
        buf = io.BytesIO()
        Image.new("RGB", (w, h), (220, 220, 220)).save(buf, format="PNG")
        return buf.getvalue()

    assert _preprocess_slab_label_crop(b"not-an-image") is None
    assert _preprocess_slab_label_crop(_png_bytes(200, 120)) is None

    # Small valid slab triggers upscale path
    upscaled = _preprocess_slab_label_crop(_png_bytes(400, 600))
    assert upscaled is not None

    # Large valid slab triggers downscale path
    downscaled = _preprocess_slab_label_crop(_png_bytes(3200, 4000))
    assert downscaled is not None

    # Conditional crop pass: triggers on slab cue missing year/cert and stops at max_lines
    slab_img = _png_bytes(500, 700)
    calls = {"n": 0}

    def fake_engine(_b):
        calls["n"] += 1
        if calls["n"] == 1:
            return ([([0], "NGC", 0.95), ([0], "ULTRA CAMEO", 0.95)], None)
        return ([([0], "2024SClad50C", 0.95), ([0], "8166626-027", 0.95)], None)

    with patch("apps.vision.ocr._get_ocr_engine", return_value=fake_engine):
        out = extract_text_from_images([(slab_img, "image/png")], max_lines=3)
    assert calls["n"] == 2
    assert "2024SClad50C" in out

    # Deadline expiry inside crop pass breaks cleanly
    t0 = time.monotonic()
    with (
        patch("apps.vision.ocr._get_ocr_engine", return_value=lambda _b: ([([0], "NGC", 0.95)], None)),
        patch("apps.vision.ocr.time.monotonic", side_effect=[t0, t0, t0 + 10.0]),
    ):
        extract_text_from_images([(slab_img, "image/png")], deadline=t0 + 5.0)

    # Small image skips slab crop pass via `if not cropped: continue`
    with patch("apps.vision.ocr._get_ocr_engine", return_value=lambda _b: ([([0], "NGC", 0.95)], None)):
        assert extract_text_from_images([(_png_bytes(100, 100), "image/png")]) == "NGC"
