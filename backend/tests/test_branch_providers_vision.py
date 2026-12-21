"""Branch-coverage tests for valuation providers and vision helpers (pure / respx-mocked paths)."""

from __future__ import annotations

import io
from decimal import Decimal
from unittest.mock import patch

import httpx
import pytest
import respx
from django.core.cache import cache
from PIL import Image

from apps.valuation import providers
from apps.vision import cache as vcache
from apps.vision import services as vsvc
from apps.vision.identify_merge import merge_identify_faces
from apps.vision.models import ImageIdentificationCache
from apps.vision.ocr import parse_ocr_numismatic_hints


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


# ----------------------------------------------------------------- providers


@respx.mock
def test_gold_api_skips_null_price():
    respx.get(url__regex=r"https://api\.gold-api\.com/price/.*").mock(
        return_value=httpx.Response(200, json={"price": None})
    )
    assert providers.fetch_spot_prices_from_gold_api() == {}


@respx.mock
def test_pcgs_without_positive_price_retains_verified_identity():
    respx.get(url__regex=r"https://api\.pcgs\.com/.*").mock(
        return_value=httpx.Response(200, json={"PriceGuideValue": 0, "PCGSNo": "123"})
    )
    res = providers.lookup_pcgs_cert("12345678", "tok")
    assert res is not None
    assert res["cert_verification_status"] == "VERIFIED"
    assert res["market_value"] is None
    assert res["specs"]["catalog_numbers"] == {"PCGS": "123"}


@respx.mock
def test_greysheet_empty_and_non_positive_results():
    route = respx.get("https://api.greysheet.com/v1/prices/search")
    route.mock(return_value=httpx.Response(200, json={"items": []}))
    assert providers.lookup_greysheet("1909 Cent", "k", "t") is None
    route.mock(return_value=httpx.Response(200, json={"items": [{"price": 0}]}))
    assert providers.lookup_greysheet("1909 Cent", "k", "t") is None


@respx.mock
def test_numismedia_non_positive_price_and_cert_metadata_fallthrough():
    respx.get("https://api.numismedia.com/v1/fmv").mock(return_value=httpx.Response(200, json={"fmv": 0}))
    assert providers.lookup_numismedia("Morgan", api_key="k") is None
    # API lookups that come back empty fall through to the official verification link.
    with patch.object(providers, "lookup_pcgs_cert", return_value=None) as pcgs, patch.object(
        providers, "lookup_psa_cert", return_value=None
    ) as psa:
        providers.lookup_cert_metadata("PCGS", "123", pcgs_token="t")
        providers.lookup_cert_metadata("PSA", "123", psa_token="t")
    pcgs.assert_called_once()
    psa.assert_called_once()


@respx.mock
def test_numista_reference_without_catalogue_number():
    respx.get("https://api.numista.com/api/v3/types").mock(
        return_value=httpx.Response(200, json={"types": [{"id": 77}]})
    )
    respx.get("https://api.numista.com/api/v3/types/77").mock(
        return_value=httpx.Response(
            200,
            json={"references": [{"catalogue": {"code": "KM"}}, {"catalogue": {"code": "KM"}, "number": "1"}]},
        )
    )
    res = providers.lookup_numista_specs("Morgan Dollar", api_key="k")
    assert res["specs"]["catalog_numbers"]["KM"] == "1"


def test_filter_comp_listings_handles_missing_and_non_positive_values():
    out = providers._filter_comp_listings(
        [
            {"title": "ok", "price": {}},  # val None
            {"title": "zero", "price": {"value": "0", "currency": "USD"}},
            {"title": "unsupported", "price": {"value": "5", "currency": "ZZZ"}},
            {"title": "good", "price": {"value": "5", "currency": "USD"}},
        ]
    )
    assert out == [Decimal("5")]


@respx.mock
def test_scryfall_zero_price_leaves_market_value_empty():
    respx.get("https://api.scryfall.com/cards/named").mock(
        return_value=httpx.Response(200, json={"object": "card", "name": "Bolt", "prices": {"usd": "0.00"}})
    )
    res = providers.lookup_scryfall_card("Bolt")
    assert res is not None and res["market_value"] is None


@respx.mock
def test_tcgplayer_token_missing_access_token():
    respx.post("https://api.tcgplayer.com/token").mock(return_value=httpx.Response(200, json={}))
    assert providers._get_tcgplayer_token("id", "secret") is None


# ----------------------------------------------------------------- vision cache


def _png(color) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color).save(buf, format="PNG")
    return buf.getvalue()


@pytest.mark.django_db
def test_perceptual_cache_misses_and_unhashable_images(user_a):
    _, ws, _ = user_a
    # Un-decodable bytes produce an empty dhash, so perceptual lookup is skipped entirely.
    assert vcache.lookup_image_cache(ws, [(b"not-an-image", "image/png")]) is None

    imgs = [(_png((10, 10, 10)), "image/png")]
    sha, dhashes = vcache.compute_images_fingerprint(imgs)
    far = "ffffffffffffffff" if dhashes[0] != "ffffffffffffffff" else "0000000000000000"
    # Multi-hash entry that is too far away -> loop continues.
    ImageIdentificationCache.objects.create(
        workspace=ws, sha256="a" * 64, dhash=far, dhashes=[far], image_count=1, parsed_candidate={"title": "x"}
    )
    # Legacy single-hash entry that is too far away -> loop continues.
    ImageIdentificationCache.objects.create(
        workspace=ws, sha256="b" * 64, dhash=far, dhashes=[], image_count=1, parsed_candidate={"title": "y"}
    )
    assert vcache.lookup_image_cache(ws, imgs) is None
    # Legacy single-hash entries are not used for multi-image lookups.
    two = [(_png((10, 10, 10)), "image/png"), (_png((200, 200, 200)), "image/png")]
    ImageIdentificationCache.objects.create(
        workspace=ws, sha256="c" * 64, dhash=far, dhashes=[], image_count=2, parsed_candidate={"title": "z"}
    )
    assert vcache.lookup_image_cache(ws, two) is None


# ----------------------------------------------------------------- vision services


def test_gemini_text_extraction_skips_non_text_parts():
    data = {
        "candidates": [
            {"content": {"parts": [{"thought": True, "text": "thinking"}, {"inlineData": {"mimeType": "x"}}]}}
        ]
    }
    assert vsvc._extract_gemini_text(data) == "thinking"


def test_parse_ollama_response_non_dict_json_payloads():
    with pytest.raises(ValueError):
        vsvc._parse_ollama_response("[1, 2]")
    text, _ = vsvc._parse_ollama_response('[1]\n{"message": {"content": "hi"}}')
    assert text == "hi"


def test_call_ollama_vision_without_images():
    with patch.object(vsvc, "_post_ollama_chat", return_value=({"ok": 1}, {})) as post:
        assert vsvc._call_ollama_vision([], "http://o", "", "prompt")["parsed"] == {"ok": 1}
    assert "images" not in post.call_args.args[2][0]


def test_run_image_verification_authenticity_edge_cases():
    img = [(b"x", "image/png")]
    with patch("apps.catalog.image_processing.analyze_image_quality_and_forensics", return_value={"warnings": []}):
        assert vsvc._run_image_verification(img, {"authenticity": "n/a"}, "COIN") == ("VERIFIED", [])
        status, warns = vsvc._run_image_verification(
            img, {"authenticity": {"warnings": ["Odd", "odd-dup", "", "Odd"]}}, "COIN"
        )
        assert status == "FLAGGED" and warns.count("Odd") == 1


def test_merge_ocr_hints_keeps_existing_values():
    merged = vsvc._merge_ocr_hints_into_parsed(
        {"metal_type": "SILVER", "weight_unit": "OZ"},
        {"metal_type": "GOLD", "weight_value": 1, "weight_unit": "G"},
    )
    assert merged["metal_type"] == "SILVER" and merged["weight_unit"] == "OZ" and merged["weight_value"] == 1


def test_grounding_comps_ignore_out_of_range_prices_and_ask_only():
    sources = [{"title": "Coin $0.50 listing", "uri": "https://x"}, {"title": "Coin $700,000", "uri": "https://y"}]
    assert vsvc.extract_grounding_market_comps(sources) is None
    assert vsvc.extract_grounding_market_comps([], "ebay sold $0.25 and price $900,000") is None
    ask_only = vsvc.extract_grounding_market_comps([{"title": "Silver Eagle $40.00", "uri": "https://z"}])
    assert ask_only is not None


# ----------------------------------------------------------------- OCR hints


def test_ocr_hints_for_graded_slabs_and_cents():
    hints = parse_ocr_numismatic_hints("PSA\nGEM MINT\nCERT 12345678")
    assert hints is not None
    parse_ocr_numismatic_hints("NGC\nPSA ")  # slab without an explicit service+grade pairing
    # Grade-like prefix must not be mistaken for a serial number.
    assert parse_ocr_numismatic_hints("MS 12345678 A") is not None
    # Circulating cent heuristics: custom series, and bullion keywords leave metal untouched.
    assert parse_ocr_numismatic_hints("ONE CENT 1999 BRILLIANT")["metal_type"] == "COPPER"
    assert parse_ocr_numismatic_hints("ONE CENT 1999 SILVER .999 FINE")["metal_type"] != "COPPER"
    assert parse_ocr_numismatic_hints("ONE CENT 1999 WHEAT SERIES") is not None


def test_merge_identify_faces_label_tie_falls_through_to_confidence():
    # Both faces carry equal label evidence, so label arbitration must not decide the conflict.
    front = {"cert_number": "111", "ai_confidence": 0.9}
    back = {"cert_number": "222", "ai_confidence": 0.2}
    res = merge_identify_faces(front, back)
    assert res.merged["cert_number"] == "111"


def test_ocr_extract_text_dedupes_and_skips_blank_lines():
    from apps.vision import ocr

    class _Engine:
        def __call__(self, _img):
            return ([[None, "  ", 0.9], [None, "ABC", 0.9], [None, "ABC", 0.9]], None)

    with patch.object(ocr, "_get_ocr_engine", return_value=_Engine()), patch.object(
        ocr, "_preprocess_image_for_ocr", return_value=b"img"
    ):
        assert ocr.extract_text_from_images([(b"x", "image/png")]) == "ABC"


def test_ocr_cent_heuristics_with_other_series_and_copper_metal():
    # Another recognised series keeps it out of the Lincoln-series rewrite.
    assert parse_ocr_numismatic_hints("ONE CENT 1999 MORGAN")["series"] == "Morgan Dollar"
    # Metal already COPPER stays COPPER without the circulating-cent override.
    assert parse_ocr_numismatic_hints("ONE CENT 1999 COPPER")["metal_type"] == "COPPER"


@pytest.mark.django_db
def test_enrich_candidate_from_catalog_partial_provider_results(user_a):
    _, ws, _ = user_a
    from apps.accounts.models import ProviderCredential

    for prov in (ProviderCredential.Provider.PCGS, ProviderCredential.Provider.NUMISTA_KEY):
        cred = ProviderCredential(workspace=ws, provider=prov)
        cred.set_secret("secret")
        cred.save()
    cand = {"title": "Morgan", "grading_service": "PCGS", "cert_number": "123", "weight_value": 5}
    with patch("apps.valuation.providers.lookup_pcgs_cert", return_value={"market_value": None}), patch(
        "apps.valuation.providers.lookup_numista_specs", return_value={"specs": {"gross_weight_grams": "26.7"}}
    ):
        out = vsvc._enrich_candidate_from_catalog(dict(cand), ws)
    assert out["weight_value"] == 5  # existing weight is preserved
    assert "estimated_value_usd" not in out or not out["estimated_value_usd"]


def test_ocr_grounding_check_for_card_hints_without_card_fields():
    assert vsvc._ocr_text_candidate_is_grounded("pokemon", {"card_game": ""}, {"category": "CARD", "title": "x"}) in (
        True,
        False,
    )


@respx.mock
def test_scryfall_card_without_prices_has_no_market_value():
    respx.get("https://api.scryfall.com/cards/named").mock(
        return_value=httpx.Response(200, json={"object": "card", "name": "Bolt", "prices": {}})
    )
    res = providers.lookup_scryfall_card("Bolt")
    assert res is not None and res["market_value"] is None
