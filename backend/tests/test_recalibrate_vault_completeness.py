from __future__ import annotations

import io
import json
from decimal import Decimal

import httpx
import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from PIL import Image

from apps.accounts.models import ProviderCredential, Workspace
from apps.catalog.models import CollectionItem, ItemPhoto
from apps.catalog.weight_and_metal import (
    apply_stamped_weight_and_metal_to_item,
    normalize_item_physical_specs,
)
from apps.valuation.models import SpotPriceSnapshot, ValuationHistory
from apps.valuation.pricing_sync import run_daily_local_pricing_sync
from apps.vision.services import inspect_item_weight_and_specs_from_photos


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(210, 180, 90)).save(buf, format="PNG")
    return buf.getvalue()


def test_speculative_notes_ignored_and_gross_weight_and_card_fixed():
    # 1. Speculative "(likely 100g based on ...)" in notes must NOT stamp weight_value=100g
    legoa = CollectionItem(
        category=CollectionItem.Category.BAR,
        title="Legoa 999.95 Silver Ingot",
        notes="Mint: Legoa\nItem is a silver ingot (likely 100g based on standard Legoa product)",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("0.000000"),
        weight_unit=CollectionItem.WeightUnit.G,
        purity=Decimal("0.999500"),
    )
    apply_stamped_weight_and_metal_to_item(legoa)
    assert legoa.weight_value == Decimal("0.000000")

    # 2. Stale 0.0622g gross weight on 1 oz AVDP copper round corrected to 28.3495g
    copper = CollectionItem(
        category=CollectionItem.Category.ROUND,
        title="Cannabis Legalize It Copper Round",
        metal_type=CollectionItem.MetalType.COPPER,
        weight_value=Decimal("1.000000"),
        weight_unit=CollectionItem.WeightUnit.OZ_AVDP,
        purity=Decimal("0.999000"),
        gross_weight_grams=Decimal("0.0622"),
    )
    assert normalize_item_physical_specs(copper) is True
    assert copper.gross_weight_grams == Decimal("28.3495")

    # 3. Bullion round mistakenly tagged CARD (with no card_game) reclassified to ROUND
    utopia_card = CollectionItem(
        category=CollectionItem.Category.CARD,
        title="2026 Republic Of Utopia Cannabis Themed Gold Round",
        notes="Country: REPUBLIC OF UTOPIA\nEncased in protective card holder.",
        metal_type=CollectionItem.MetalType.GOLD,
        weight_value=Decimal("0.001000"),
        weight_unit=CollectionItem.WeightUnit.OZ_T,
        purity=Decimal("0.999000"),
        gross_weight_grams=Decimal("0.0622"),
    )
    assert normalize_item_physical_specs(utopia_card) is True
    assert utopia_card.category == CollectionItem.Category.ROUND
    assert utopia_card.gross_weight_grams == Decimal("0.0311")


@pytest.mark.django_db
def test_photo_weight_inspector_and_recalibrate_completeness(respx_mock):
    user = get_user_model().objects.create_user(email="vault_photo@example.com", password="pw")
    ws = Workspace.objects.create(name="Photo Vault", slug="photo-vault", owner=user)
    cred = ProviderCredential(workspace=ws, provider=ProviderCredential.Provider.GEMINI)
    cred.set_secret("fake-gemini-key")
    cred.save()
    pcgs_cred = ProviderCredential(workspace=ws, provider=ProviderCredential.Provider.PCGS)
    pcgs_cred.set_secret("fake-pcgs-token")
    pcgs_cred.save()

    SpotPriceSnapshot.objects.create(metal_type=CollectionItem.MetalType.SILVER, price_usd_per_troy_oz=Decimal("42.0000"))
    SpotPriceSnapshot.objects.create(metal_type=CollectionItem.MetalType.GOLD, price_usd_per_troy_oz=Decimal("3650.0000"))
    SpotPriceSnapshot.objects.create(metal_type=CollectionItem.MetalType.COPPER, price_usd_per_troy_oz=Decimal("0.3300"))
    run_daily_local_pricing_sync(sources=["CURATED_PACKS"], offline=True)

    # Item 1: Missing weight/gross/specs/narrative with photo
    legoa = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.BAR,
        title="Legoa 999.95 Silver Ingot",
        notes="Mint: Legoa\nItem is a silver ingot (likely 100g based on standard Legoa product)",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("0.000000"),
        weight_unit=CollectionItem.WeightUnit.G,
        purity=Decimal("0.999500"),
        market_value_unit=Decimal("10.00"),
        valuation_source=CollectionItem.ValuationSource.AI_ESTIMATE,
    )
    ItemPhoto.objects.create(
        workspace=ws,
        item=legoa,
        label=ItemPhoto.Label.OBVERSE,
        image=SimpleUploadedFile("legoa.png", _make_png_bytes(), content_type="image/png"),
    )

    # Item 2: USER-locked market value + USER-locked weight must stay untouched
    locked = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="1880 Morgan Silver Dollar",
        series="Morgan Dollar",
        year="1880",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("26.730000"),
        weight_unit=CollectionItem.WeightUnit.G,
        purity=Decimal("0.900000"),
        market_value_unit=Decimal("777.00"),
        valuation_source=CollectionItem.ValuationSource.MANUAL,
        specs_provenance={"market_value_unit": "USER", "weight_value": "USER"},
    )
    ItemPhoto.objects.create(
        workspace=ws,
        item=locked,
        label=ItemPhoto.Label.OBVERSE,
        image=SimpleUploadedFile("morgan.png", _make_png_bytes(), content_type="image/png"),
    )

    gemini_url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
    respx_mock.post(gemini_url).mock(
        side_effect=[
            httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": json.dumps(
                                            {
                                                "category": "BAR",
                                                "metal_type": "SILVER",
                                                "weight_value": 100.0,
                                                "weight_unit": "G",
                                                "purity": 0.9995,
                                                "gross_weight_grams": 100.0,
                                                "weight_confidence": "HIGH",
                                                "weight_evidence": "Stamped 100g .9995 FINE SILVER on bar obverse",
                                                "country": "Switzerland",
                                                "mint_or_refiner": "Legoa",
                                                "composition": "99.95% Silver",
                                                "diameter_mm": 50.0,
                                                "thickness_mm": 4.2,
                                                "edge_type": "Plain",
                                                "designer": "Legoa Mint",
                                                "mintage": 5000,
                                                "collectibility_tier": "BULLION",
                                                "hold_outlook": "Tracks fine silver spot.",
                                                "valuation_drivers": ["Stamped 100g .9995 silver ingot"],
                                            }
                                        )
                                    }
                                ]
                            }
                        }
                    ]
                },
            ),
            httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": json.dumps(
                                            {
                                                "category": "COIN",
                                                "metal_type": "SILVER",
                                                "weight_value": 50.0,
                                                "weight_unit": "G",
                                                "purity": 0.90,
                                                "gross_weight_grams": 26.73,
                                                "weight_confidence": "HIGH",
                                                "weight_evidence": "Morgan Silver Dollar",
                                                "estimated_grade": "XF40",
                                                "composition": "90% Silver, 10% Copper",
                                                "diameter_mm": 38.1,
                                                "thickness_mm": 2.4,
                                                "edge_type": "Reeded",
                                                "designer": "George T. Morgan",
                                                "mintage": 12600000,
                                            }
                                        )
                                    }
                                ]
                            }
                        }
                    ]
                },
            ),
        ]
    )

    # Direct unit test on inspect_item_weight_and_specs_from_photos first
    out = io.StringIO()
    call_command(
        "recalibrate_vault_valuations",
        workspace=ws.slug,
        inspect_photos=True,
        hydrate=True,
        apply=True,
        sleep=0.0,
        stdout=out,
    )
    summary = json.loads(out.getvalue())
    assert summary["scanned"] == 2
    assert summary["photo_inspected"] == 2
    assert summary["skipped_user_locked"] == 1

    legoa.refresh_from_db()
    assert legoa.weight_value == Decimal("100.000000")
    assert legoa.weight_unit == CollectionItem.WeightUnit.G
    assert legoa.gross_weight_grams == Decimal("100.0000")
    assert legoa.country == "Switzerland"
    assert legoa.composition == "99.95% Silver"
    assert legoa.melt_value_unit > Decimal("130.00")
    assert legoa.market_value_unit >= legoa.melt_value_unit
    assert legoa.specs_provenance["weight_value"] == "VISION_PHOTO"
    assert ValuationHistory.objects.filter(item=legoa).count() == 1

    locked.refresh_from_db()
    assert locked.weight_value == Decimal("26.730000")
    assert locked.market_value_unit == Decimal("777.00")
    assert locked.estimated_grade == "XF40"
    assert locked.specs_provenance["market_value_unit"] == "USER"
    assert locked.specs_provenance["weight_value"] == "USER"

    # Also verify inspect_item_weight_and_specs_from_photos returns None when item has no photos
    bare = CollectionItem.objects.create(workspace=ws, title="No Photo Coin")
    assert inspect_item_weight_and_specs_from_photos(bare, ws) is None


@pytest.mark.django_db(transaction=True)
def test_recalibrate_corrects_misidentified_non_user_title_and_runs_with_workers(respx_mock):
    user = get_user_model().objects.create_user(email="workers_photo@example.com", password="pw")
    ws = Workspace.objects.create(name="Workers Vault", slug="workers-vault", owner=user)
    cred = ProviderCredential(workspace=ws, provider=ProviderCredential.Provider.GEMINI)
    cred.set_secret("fake-gemini-key")
    cred.save()
    SpotPriceSnapshot.objects.create(metal_type=CollectionItem.MetalType.SILVER, price_usd_per_troy_oz=Decimal("42.0000"))
    run_daily_local_pricing_sync(sources=["CURATED_PACKS"], offline=True)

    mis_id = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.SLAB,
        title="1995-S American Silver Eagle Proof",
        series="Silver Eagle",
        year="1995",
        mint_mark="S",
        denomination="25C",
        cert_number="60260132",
        grading_service=CollectionItem.GradingService.NGC,
        grade="PF67",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("1.000000"),
        weight_unit=CollectionItem.WeightUnit.OZ_T,
        purity=Decimal("0.999000"),
        specs_provenance={"title": "AI", "series": "AI"},
    )
    ItemPhoto.objects.create(
        workspace=ws,
        item=mis_id,
        label=ItemPhoto.Label.OBVERSE,
        image=SimpleUploadedFile("qtr.png", _make_png_bytes(), content_type="image/png"),
    )

    user_title = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="My Custom Morgan Title",
        series="Morgan Dollar",
        year="1880",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("26.730000"),
        weight_unit=CollectionItem.WeightUnit.G,
        purity=Decimal("0.900000"),
        specs_provenance={"title": "USER"},
    )
    ItemPhoto.objects.create(
        workspace=ws,
        item=user_title,
        label=ItemPhoto.Label.OBVERSE,
        image=SimpleUploadedFile("mrg.png", _make_png_bytes(), content_type="image/png"),
    )

    gemini_url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
    respx_mock.post(gemini_url).mock(
        return_value=httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "corrected_title": "1995-S Washington Quarter Silver Proof",
                                            "category": "SLAB",
                                            "metal_type": "SILVER",
                                            "weight_value": 0.2008,
                                            "weight_unit": "OZ_T",
                                            "purity": 0.90,
                                            "gross_weight_grams": 6.25,
                                            "weight_confidence": "HIGH",
                                            "weight_evidence": "NGC 1995-S 25C PF67 Ultra Cameo",
                                            "series": "Washington Quarter",
                                            "denomination": "25C",
                                            "cert_number": "8870305-321",
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        )
    )

    out = io.StringIO()
    call_command(
        "recalibrate_vault_valuations",
        workspace=ws.slug,
        inspect_photos=True,
        apply=True,
        workers=2,
        sleep=0.0,
        stdout=out,
    )
    summary = json.loads(out.getvalue())
    assert summary["scanned"] == 2
    assert summary["photo_inspected"] == 2

    mis_id.refresh_from_db()
    assert mis_id.title == "1995-S Washington Quarter Silver Proof"
    assert mis_id.series == "Washington Quarter"
    assert mis_id.cert_number == "8870305-321"
    assert mis_id.weight_value == Decimal("6.250000")
    assert mis_id.weight_unit == CollectionItem.WeightUnit.G
    assert mis_id.purity == Decimal("0.900000")
    assert mis_id.valuation_source == CollectionItem.ValuationSource.LOCAL_GUIDE

    user_title.refresh_from_db()
    assert user_title.title == "My Custom Morgan Title"


@pytest.mark.django_db
def test_decimal_conversion_rate_notes_paper_weight_and_skip_photo_complete(respx_mock):
    from apps.catalog.weight_and_metal import parse_stamped_weight

    # 1. Conversion rate "0.715 ozt/$1" in notes must NOT tear at decimal or parse as 715 ozt
    rate_note = "Constitutional silver: $50.00 face × 0.715 ozt/$1 = 35.7500 fine ozt."
    ase = CollectionItem(
        category=CollectionItem.Category.COIN,
        title="Demo 2024 American Silver Eagle",
        denomination="$50.00 face",
        notes=rate_note,
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("1.000000"),
        weight_unit=CollectionItem.WeightUnit.OZ_T,
        purity=Decimal("0.999000"),
    )
    apply_stamped_weight_and_metal_to_item(ase)
    assert ase.weight_value < Decimal("50.000000")
    assert parse_stamped_weight("Rate 0.715 ozt/$1 per dollar") is None

    # 2. Non-Goldback PAPER currency clears bogus weight (622g -> 0 ozt, 1.0g gross)
    frn = CollectionItem(
        category=CollectionItem.Category.PAPER,
        title="United States One Dollar Federal Reserve Note",
        metal_type=CollectionItem.MetalType.NONE,
        weight_value=Decimal("622.000000"),
        weight_unit=CollectionItem.WeightUnit.G,
        gross_weight_grams=Decimal("622.0000"),
    )
    assert normalize_item_physical_specs(frn) is True
    assert frn.weight_value == Decimal("0.000000")
    assert frn.gross_weight_grams == Decimal("1.0000")

    # 3. --skip-photo-complete skips vision call on items with VISION_PHOTO provenance
    user = get_user_model().objects.create_user(email="skip_photo@example.com", password="pw")
    ws = Workspace.objects.create(name="Skip Photo Vault", slug="skip-photo-vault", owner=user)
    cred = ProviderCredential(workspace=ws, provider=ProviderCredential.Provider.GEMINI)
    cred.set_secret("fake-gemini-key")
    cred.save()
    SpotPriceSnapshot.objects.create(metal_type=CollectionItem.MetalType.SILVER, price_usd_per_troy_oz=Decimal("42.0000"))
    run_daily_local_pricing_sync(sources=["CURATED_PACKS"], offline=True)

    done_item = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="1880 Morgan Dollar",
        series="Morgan Dollar",
        year="1880",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("26.730000"),
        weight_unit=CollectionItem.WeightUnit.G,
        purity=Decimal("0.900000"),
        specs_provenance={"weight_value": "VISION_PHOTO"},
    )
    ItemPhoto.objects.create(
        workspace=ws,
        item=done_item,
        label=ItemPhoto.Label.OBVERSE,
        image=SimpleUploadedFile("done.png", _make_png_bytes(), content_type="image/png"),
    )
    route = respx_mock.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent").mock(
        return_value=httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "{}"}]}}]})
    )

    out = io.StringIO()
    call_command(
        "recalibrate_vault_valuations",
        workspace=ws.slug,
        inspect_photos=True,
        skip_photo_complete=True,
        apply=True,
        stdout=out,
    )
    summary = json.loads(out.getvalue())
    assert summary["scanned"] == 1
    assert summary["photo_inspected"] == 0
    assert route.call_count == 0
