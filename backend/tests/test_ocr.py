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
