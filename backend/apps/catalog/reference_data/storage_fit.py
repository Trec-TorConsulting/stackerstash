from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any


def load_storage_fit_corpus(*, chunks_dir: Path | None = None) -> list[dict[str, Any]]:
    """Load storage fit recommendations from the compiled storage_fit corpus chunk."""
    from apps.catalog.corpus_runtime import load_compiled_chunk

    return load_compiled_chunk("storage_fit", chunks_dir=chunks_dir)

# ---------------------------------------------------------------------------
# Coin Diameter to Air-Tite & Lighthouse Capsule Mapping
# ---------------------------------------------------------------------------
AIR_TITE_CAPSULE_TABLE: list[dict[str, Any]] = [
    {"min_mm": 4.0, "max_mm": 7.5, "max_thickness_mm": 1.5, "direct_fit": "Micro-A8", "ring_model": "Direct-Fit", "tube_family": "A", "examples": "1/2000–1/1000 ozt micro gold rounds"},
    {"min_mm": 7.6, "max_mm": 10.5, "max_thickness_mm": 1.6, "direct_fit": "Micro-A11", "ring_model": "Direct-Fit", "tube_family": "A", "examples": "1/500 ozt micro gold, 0.5 g gold rounds"},
    {"min_mm": 10.6, "max_mm": 12.9, "max_thickness_mm": 1.8, "direct_fit": "A13", "ring_model": "Direct-Fit", "tube_family": "A", "examples": "1 g gold rounds, 1/100 ozt fractional"},
    {"min_mm": 13.0, "max_mm": 16.5, "max_thickness_mm": 1.8, "direct_fit": "A16", "ring_model": "A-Ring", "tube_family": "A", "examples": "US 1/10 oz Gold Eagle, Dime, 1/10 oz Maple"},
    {"min_mm": 16.6, "max_mm": 19.5, "max_thickness_mm": 2.0, "direct_fit": "A19", "ring_model": "A-Ring", "tube_family": "A", "examples": "US Penny, US 1/4 oz Gold Eagle"},
    {"min_mm": 19.6, "max_mm": 21.5, "max_thickness_mm": 2.2, "direct_fit": "T21", "ring_model": "T-Ring", "tube_family": "T", "examples": "US Nickel, US $5 Half Eagle"},
    {"min_mm": 21.6, "max_mm": 24.5, "max_thickness_mm": 2.2, "direct_fit": "T24", "ring_model": "T-Ring", "tube_family": "T", "examples": "US Quarter, British Sovereign"},
    {"min_mm": 24.6, "max_mm": 27.5, "max_thickness_mm": 2.4, "direct_fit": "H27", "ring_model": "H-Ring", "tube_family": "H", "examples": "US 1/2 oz Gold Eagle, US $10 Gold Eagle"},
    {"min_mm": 27.6, "max_mm": 30.6, "max_thickness_mm": 2.8, "direct_fit": "H30", "ring_model": "H-Ring", "tube_family": "H", "examples": "US Half Dollar (30.6mm), 1 oz Gold Maple (30.0mm)"},
    {"min_mm": 30.7, "max_mm": 32.8, "max_thickness_mm": 3.2, "direct_fit": "H32.7", "ring_model": "H-Ring", "tube_family": "H", "examples": "US 1 oz Gold Eagle (32.7mm), Krugerrand (32.77mm)"},
    {"min_mm": 32.9, "max_mm": 36.9, "max_thickness_mm": 3.3, "direct_fit": "H36", "ring_model": "H-Ring", "tube_family": "H", "examples": "Crown-sized / 33-36mm Silver Coins"},
    {"min_mm": 37.0, "max_mm": 38.1, "max_thickness_mm": 3.5, "direct_fit": "H38", "ring_model": "H-Ring", "tube_family": "H", "examples": "US Morgan & Peace Dollar (38.1mm), 1 oz Silver Maple (38.0mm)"},
    {"min_mm": 38.2, "max_mm": 39.0, "max_thickness_mm": 3.5, "direct_fit": "H39", "ring_model": "H-Ring", "tube_family": "H", "examples": "Standard 1 oz Generic Silver Rounds (39.0mm)"},
    {"min_mm": 39.1, "max_mm": 40.6, "max_thickness_mm": 3.5, "direct_fit": "H40.6", "ring_model": "H-Ring", "tube_family": "H", "examples": "American Silver Eagle (40.6mm)"},
]

DEEP_WELL_CAPSULE_TABLE: list[dict[str, Any]] = [
    {"min_mm": 38.0, "max_mm": 40.6, "min_thickness_mm": 3.6, "max_thickness_mm": 7.2, "direct_fit": "X6 / Deep-Well 39-40mm", "ring_model": "X-Ring / Deep-Well", "lighthouse_caps": "CAPS 39/40 Deep", "examples": "2 oz Queen's Beast, 2 oz Kraken, High-Relief 2 oz Silver"},
    {"min_mm": 40.7, "max_mm": 51.0, "min_thickness_mm": 2.5, "max_thickness_mm": 8.0, "direct_fit": "X45 / X50", "ring_model": "X-Ring", "lighthouse_caps": "CAPS 45-50", "examples": "2 oz–3 oz Wide Silver Rounds, Medallions"},
    {"min_mm": 51.1, "max_mm": 66.0, "min_thickness_mm": 2.5, "max_thickness_mm": 9.0, "direct_fit": "Y65", "ring_model": "Y-Ring", "lighthouse_caps": "CAPS XL 53-65", "examples": "5 oz Libertads, 5 oz Perth Lunar"},
    {"min_mm": 66.1, "max_mm": 78.0, "min_thickness_mm": 3.0, "max_thickness_mm": 12.0, "direct_fit": "Y76 / Z-ATB", "ring_model": "Direct-Fit 5 oz ATB", "lighthouse_caps": "CAPS XL 76", "examples": "5 oz America the Beautiful (76.2mm), 10 oz Kookaburra"},
    {"min_mm": 78.1, "max_mm": 105.0, "min_thickness_mm": 5.0, "max_thickness_mm": 18.0, "direct_fit": "Z100 / Kilo Capsule", "ring_model": "Kilo Direct-Fit", "lighthouse_caps": "CAPS XL 101", "examples": "1 kg Silver Coins (Perth Lunar/Kookaburra 100.6mm)"},
]

LIGHTHOUSE_CAPS_TABLE: list[dict[str, Any]] = [
    {"min_mm": 14.0, "max_mm": 25.0, "series": "CAPS 14–25", "note": "Exact-mm snap capsules (1mm increments)"},
    {"min_mm": 25.1, "max_mm": 35.0, "series": "CAPS 26–35", "note": "Exact-mm snap capsules (1mm increments)"},
    {"min_mm": 35.1, "max_mm": 41.0, "series": "CAPS 36–41", "note": "Includes CAPS 38 (Morgan/Maple) and CAPS 41 (ASE)"},
    {"min_mm": 41.1, "max_mm": 50.0, "series": "CAPS 42–50", "note": "Large crown & 2 oz medallions"},
    {"min_mm": 50.1, "max_mm": 101.0, "series": "CAPS XL", "note": "5 oz, 10 oz, and 1 kg oversized coins"},
]

QUADRUM_INTERCEPT_TABLE: list[dict[str, Any]] = [
    {"min_mm": 14.0, "max_mm": 41.0, "model": "Quadrum / Quadrum Intercept (50x50mm)", "max_thickness_mm": 3.3, "note": "Square 50x50mm archival capsule; Intercept foam neutralizes tarnish gases"},
    {"min_mm": 10.0, "max_mm": 26.0, "model": "Quadrum Mini (38x38mm)", "max_thickness_mm": 3.0, "note": "Compact square capsule for fractional gold and small coins"},
    {"min_mm": 41.1, "max_mm": 58.0, "model": "Quadrum XL (67x67mm)", "max_thickness_mm": 4.5, "note": "Oversized square capsule for crowns and 2 oz coins"},
]

AIR_TITE_TUBE_OD_MAP: dict[str, dict[str, Any]] = {
    "A": {"tube_model": "Model A Tube", "capsule_od_mm": 30.94, "capacity": 20, "note": "Holds A16–A24 capsules"},
    "T": {"tube_model": "Model T Tube", "capsule_od_mm": 36.50, "capacity": 20, "note": "Holds T20–T30 capsules"},
    "H": {"tube_model": "Model H Tube", "capsule_od_mm": 44.45, "capacity": 20, "note": "Holds H27–H40.6 capsules"},
    "I": {"tube_model": "Model I Tube", "capsule_od_mm": 51.59, "capacity": 20, "note": "Holds I-series / X-ring oversized capsules"},
}

# ---------------------------------------------------------------------------
# Cardboard & Plastic 2x2 Flips (PVC vs. Archival Mylar)
# ---------------------------------------------------------------------------
FLIP_2X2_WINDOW_TABLE: list[dict[str, Any]] = [
    {"min_mm": 10.0, "max_mm": 18.5, "window_mm": 17.9, "frame_size": "2x2 (or 1.5x1.5 mini)", "label": "Dime / 1/10 oz Window (17.9–19mm)"},
    {"min_mm": 18.6, "max_mm": 20.5, "window_mm": 20.5, "frame_size": "2x2", "label": "Cent / 1/4 oz Window (20.5mm)"},
    {"min_mm": 20.6, "max_mm": 23.0, "window_mm": 23.0, "frame_size": "2x2", "label": "Nickel Window (23.0mm)"},
    {"min_mm": 23.1, "max_mm": 25.0, "window_mm": 25.0, "frame_size": "2x2", "label": "Quarter Window (25.0mm)"},
    {"min_mm": 25.1, "max_mm": 27.5, "window_mm": 27.5, "frame_size": "2x2", "label": "Small Dollar / 1/2 oz Gold Window (27.5mm)"},
    {"min_mm": 27.6, "max_mm": 31.5, "window_mm": 31.5, "frame_size": "2x2", "label": "Half Dollar Window (31.5mm)"},
    {"min_mm": 31.6, "max_mm": 40.6, "window_mm": 40.0, "frame_size": "2x2", "label": "Silver Dollar / 1 oz Bullion Window (38.1–40mm)"},
    {"min_mm": 40.7, "max_mm": 55.0, "window_mm": 50.0, "frame_size": "2.5x2.5", "label": "2.5x2.5 Crown / Oversized Flip (50mm)"},
]

PLASTIC_FLIP_TYPES: dict[str, dict[str, Any]] = {
    "PVC": {
        "holder_material": "PVC",
        "pvc_risk": True,
        "archival_safe": False,
        "label": "Soft Vinyl / PVC 2x2 Flip",
        "preservation_alert": "PVC plasticizers can leach over time and cause green slime/verdigris on copper and silver. Re-house into archival Mylar (Saflip) or an Air-Tite capsule.",
    },
    "MYLAR": {
        "holder_material": "MYLAR",
        "pvc_risk": False,
        "archival_safe": True,
        "label": "Archival Mylar / PET Double-Pocket Flip (e.g., Saflip, Guardhouse Mylar)",
        "preservation_alert": None,
    },
    "CARDBOARD_MYLAR": {
        "holder_material": "CARDBOARD_MYLAR",
        "pvc_risk": False,
        "archival_safe": True,
        "label": "Cardboard 2x2 Mylar-Window Flip (Stapled or Self-Adhesive)",
        "preservation_alert": None,
    },
}

# ---------------------------------------------------------------------------
# Bar Capsules & Bar Holders
# ---------------------------------------------------------------------------
BAR_CAPSULE_TABLE: list[dict[str, Any]] = [
    {"key": "1G_MINTED", "weight_g": 1.0, "length_mm": 15.0, "width_mm": 9.0, "max_thickness_mm": 1.5, "capsule": "1g Micro Bar Capsule (15x9mm)", "shape": "RECTANGULAR"},
    {"key": "5G_MINTED", "weight_g": 5.0, "length_mm": 23.0, "width_mm": 14.0, "max_thickness_mm": 2.0, "capsule": "5g Minted Bar Capsule (23x14mm)", "shape": "RECTANGULAR"},
    {"key": "10G_MINTED", "weight_g": 10.0, "length_mm": 26.0, "width_mm": 15.5, "max_thickness_mm": 2.5, "capsule": "10g Minted Bar Capsule (26x15.5mm)", "shape": "RECTANGULAR"},
    {"key": "20G_MINTED", "weight_g": 20.0, "length_mm": 31.0, "width_mm": 18.0, "max_thickness_mm": 3.0, "capsule": "20g Minted Bar Capsule (31x18mm)", "shape": "RECTANGULAR"},
    {"key": "1OZ_GOLD_BAR", "weight_ozt": 1.0, "metal": "GOLD", "length_mm": 41.0, "width_mm": 24.0, "max_thickness_mm": 2.5, "capsule": "Air-Tite 1 oz Gold Bar Capsule (41x24mm)", "shape": "RECTANGULAR"},
    {"key": "1OZ_SILVER_BAR", "weight_ozt": 1.0, "metal": "SILVER", "length_mm": 50.29, "width_mm": 29.21, "max_thickness_mm": 3.2, "capsule": "Air-Tite 1 oz Silver Bar Capsule (50.3x29.2mm)", "shape": "RECTANGULAR"},
    {"key": "5OZ_SILVER_BAR", "weight_ozt": 5.0, "metal": "SILVER", "length_mm": 61.0, "width_mm": 36.0, "max_thickness_mm": 7.5, "capsule": "5 oz Minted Silver Bar Capsule (61x36mm)", "shape": "RECTANGULAR"},
    {"key": "10OZ_SILVER_BAR", "weight_ozt": 10.0, "metal": "SILVER", "length_mm": 89.0, "width_mm": 52.0, "max_thickness_mm": 8.0, "capsule": "Air-Tite 10 oz Silver Bar Capsule (89x52mm)", "shape": "RECTANGULAR"},
    {"key": "GEIGER_1OZ_SQUARE", "weight_ozt": 1.0, "length_mm": 32.0, "width_mm": 32.0, "max_thickness_mm": 3.8, "capsule": "Geiger 1 oz Square Capsule (32x32mm)", "shape": "SQUARE"},
]

BAR_HOLDER_CATALOG: dict[str, dict[str, Any]] = {
    "ASSAY_CARD": {
        "holder_type": "ASSAY_CARD",
        "label": "Sealed Assay Card / Blister (CertiPAMP, CertiCard, Valcambi, RCM)",
        "standard_dimensions_mm": "54.0 x 85.0 (Credit-Card Size)",
        "storage_recommendation": "Keep sealed in original assay card (preserves liquidity/premium); store in 25-count assay box or archival card sleeve.",
        "do_not_open": True,
    },
    "COMBIBAR_SHEET": {
        "holder_type": "COMBIBAR_SHEET",
        "label": "Breakaway CombiBar Protective Sheet (Valcambi 50x1g / 100x1g / 10x10g)",
        "standard_dimensions_mm": "52.0 x 74.0 (A7 Card Case)",
        "storage_recommendation": "Keep intact in original CombiBar case; snapping individual 1g bars reduces assay resale premium.",
        "do_not_open": True,
    },
    "BAR_TUBE": {
        "holder_type": "BAR_TUBE",
        "label": "1 oz Silver Bar Tube (20-count)",
        "storage_recommendation": "Store loose 1 oz minted silver bars in 20-count rectangular bar tube.",
        "do_not_open": False,
    },
    "STACKER_POUCH": {
        "holder_type": "STACKER_POUCH",
        "label": "Poured Loaf / Interlocking Stacker Pouch or Custom Acrylic Box",
        "storage_recommendation": "Too thick for standard minted bar capsules; use Intercept anti-tarnish bag, flannel pouch, or stack in vault tray.",
        "do_not_open": False,
    },
    "BAR_FLIP": {
        "holder_type": "BAR_FLIP",
        "label": "2x3 or 3x4 Archival Mylar Bar Flip",
        "storage_recommendation": "Use PVC-free Mylar bar flip (2x3 for 1 oz bars, 3x4 for 5–10 oz bars).",
        "do_not_open": False,
    },
}

# ---------------------------------------------------------------------------
# Standard Sovereign Mint Tubes & Monster Boxes
# ---------------------------------------------------------------------------
MINT_TUBE_CAPACITIES: dict[str, dict[str, Any]] = {
    "AMERICAN_SILVER_EAGLE": {"coins_per_tube": 20, "tubes_per_monster_box": 25, "total_box_coins": 500, "tube_color": "Green Top"},
    "CANADIAN_SILVER_MAPLE": {"coins_per_tube": 25, "tubes_per_monster_box": 20, "total_box_coins": 500, "tube_color": "Yellow Top"},
    "BRITISH_SILVER_BRITANNIA": {"coins_per_tube": 25, "tubes_per_monster_box": 20, "total_box_coins": 500, "tube_color": "Grey / Black Top"},
    "AUSTRIAN_SILVER_PHILHARMONIC": {"coins_per_tube": 20, "tubes_per_monster_box": 25, "total_box_coins": 500, "tube_color": "Red Top"},
    "SOUTH_AFRICAN_SILVER_KRUGERRAND": {"coins_per_tube": 25, "tubes_per_monster_box": 20, "total_box_coins": 500, "tube_color": "Red Top"},
    "AMERICAN_GOLD_EAGLE_1OZ": {"coins_per_tube": 20, "tubes_per_monster_box": 25, "total_box_coins": 500, "tube_color": "Brown Top"},
}

US_ROLL_CAPACITIES: dict[str, dict[str, Any]] = {
    "CENT": {"coins_per_roll": 50, "face_value_usd": Decimal("0.50")},
    "NICKEL": {"coins_per_roll": 40, "face_value_usd": Decimal("2.00")},
    "DIME": {"coins_per_roll": 50, "face_value_usd": Decimal("5.00"), "silver_90_net_ozt": Decimal("3.575")},
    "QUARTER": {"coins_per_roll": 40, "face_value_usd": Decimal("10.00"), "silver_90_net_ozt": Decimal("7.150")},
    "HALF_DOLLAR": {"coins_per_roll": 20, "face_value_usd": Decimal("10.00"), "silver_90_net_ozt": Decimal("7.150"), "silver_40_net_ozt": Decimal("2.950")},
    "LARGE_DOLLAR": {"coins_per_roll": 20, "face_value_usd": Decimal("20.00"), "silver_90_net_ozt": Decimal("15.468")},
}

# ---------------------------------------------------------------------------
# Trading Card Point-Thickness Protection Compatibility
# ---------------------------------------------------------------------------
CARD_THICKNESS_PT_TABLE: list[dict[str, Any]] = [
    {"point_size": 35, "thickness_mm": 0.89, "sleeve_type": "Standard Penny Sleeve", "toploader": "35pt Toploader / 35pt One-Touch", "card_types": "Standard TCG (Pokémon, MTG, Yugioh, Lorcana), standard sports base cards"},
    {"point_size": 55, "thickness_mm": 1.40, "sleeve_type": "Thick Card Sleeve", "toploader": "55pt Toploader / 55pt One-Touch", "card_types": "Topps Chrome, Panini Prizm, Optic, thick foil cards"},
    {"point_size": 75, "thickness_mm": 1.90, "sleeve_type": "Thick Card Sleeve", "toploader": "75pt Toploader / 75pt One-Touch", "card_types": "Light jersey swatch cards, vintage thick cardboard"},
    {"point_size": 100, "thickness_mm": 2.54, "sleeve_type": "Thick Card Sleeve", "toploader": "100pt Toploader / 100pt One-Touch", "card_types": "Standard game-used jersey swatch memorabilia cards"},
    {"point_size": 130, "thickness_mm": 3.30, "sleeve_type": "Extra Thick Sleeve", "toploader": "130pt Toploader / 130pt One-Touch", "card_types": "National Treasures, Immaculate RPA patches, shoe swatches"},
    {"point_size": 180, "thickness_mm": 4.57, "sleeve_type": "Super Thick Sleeve", "toploader": "180pt Toploader / 180pt One-Touch", "card_types": "Jumbo patch cards, helmet relics, encased premium autos"},
    {"point_size": 260, "thickness_mm": 6.60, "sleeve_type": "Jumbo Relic Sleeve", "toploader": "260pt One-Touch", "card_types": "Triple relic / bat barrel / oversized patch cards"},
    {"point_size": 360, "thickness_mm": 9.14, "sleeve_type": "Booklet / Ultra Relic", "toploader": "360pt One-Touch / Booklet Holder", "card_types": "Booklet cards, quad patch booklets, sneaker relics"},
]

GRADED_SLAB_DIMENSIONS: dict[str, dict[str, Any]] = {
    "PSA": {"width_mm": 80.0, "height_mm": 136.0, "thickness_mm": 6.0, "description": "Standard PSA Card Slab"},
    "PSA_TALL_BOY": {"width_mm": 98.0, "height_mm": 152.0, "thickness_mm": 6.5, "description": "PSA Tall Boy / Oversized Card Slab"},
    "BGS": {"width_mm": 82.5, "height_mm": 131.0, "thickness_mm": 8.0, "description": "Beckett Grading Services Thick Slab"},
    "CGC": {"width_mm": 81.0, "height_mm": 137.0, "thickness_mm": 7.0, "description": "CGC Cards Slab"},
    "CSG": {"width_mm": 81.0, "height_mm": 137.0, "thickness_mm": 7.0, "description": "CSG Sports Card Slab (legacy CGC merge)"},
    "SGC": {"width_mm": 84.0, "height_mm": 137.0, "thickness_mm": 7.0, "description": "SGC 'Tuxedo' Black Insert Slab"},
    "TAG": {"width_mm": 80.0, "height_mm": 136.0, "thickness_mm": 6.5, "description": "TAG Clear Acrylic Slab"},
    "HGA": {"width_mm": 81.0, "height_mm": 135.0, "thickness_mm": 7.0, "description": "HGA Custom Label Card Slab"},
    "PCGS": {"width_mm": 64.0, "height_mm": 85.0, "thickness_mm": 9.5, "description": "PCGS Standard Coin Slab"},
    "PCGS_OVERSIZED": {"width_mm": 115.0, "height_mm": 152.0, "thickness_mm": 18.0, "description": "PCGS Oversized / 5 oz ATB / Thick Coin Slab"},
    "NGC": {"width_mm": 63.5, "height_mm": 85.0, "thickness_mm": 9.5, "description": "NGC Standard Coin Slab"},
    "NGC_OVERSIZED": {"width_mm": 120.0, "height_mm": 155.0, "thickness_mm": 22.0, "description": "NGC Oversized / 5 oz–10 oz / Kilo Coin Slab"},
    "CACG": {"width_mm": 63.5, "height_mm": 85.0, "thickness_mm": 9.5, "description": "CAC Grading (CACG) Standard Coin Slab"},
    "ANACS": {"width_mm": 61.5, "height_mm": 84.0, "thickness_mm": 9.0, "description": "ANACS Modern Yellow/Blue Curved-Top Coin Slab"},
    "ANACS_SOAPBOX": {"width_mm": 54.0, "height_mm": 74.0, "thickness_mm": 7.5, "description": "ANACS Legacy Small White 'Soapbox' Holder (1990–2006)"},
    "ICG": {"width_mm": 63.5, "height_mm": 85.0, "thickness_mm": 9.5, "description": "ICG Coin Slab"},
    "PMG": {"width_mm": 204.0, "height_mm": 118.0, "thickness_mm": 4.0, "description": "PMG Large Banknote Holder"},
    "PCGS_BANKNOTE": {"width_mm": 205.0, "height_mm": 120.0, "thickness_mm": 4.0, "description": "PCGS Banknote Standard Holder"},
}


def _recommend_flip_fit(
    diameter_mm: float | None,
    holder_type: str = "",
    holder_material: str = "",
) -> dict[str, Any] | None:
    """Return cardboard/plastic 2x2 flip window size and PVC preservation risk."""
    ht = (holder_type or "").strip().upper()
    hm = (holder_material or "").strip().upper()

    flip_meta = None
    if hm == "PVC" or "PVC" in ht or "VINYL" in ht:
        flip_meta = dict(PLASTIC_FLIP_TYPES["PVC"])
    elif hm == "MYLAR" or "SAFLIP" in ht or "MYLAR" in ht or "PLASTIC" in ht:
        flip_meta = dict(PLASTIC_FLIP_TYPES["MYLAR"])
    elif "2X2" in ht or "FLIP" in ht or hm == "CARDBOARD_MYLAR":
        flip_meta = dict(PLASTIC_FLIP_TYPES["CARDBOARD_MYLAR"])

    window_match = None
    if diameter_mm is not None:
        for row in FLIP_2X2_WINDOW_TABLE:
            if row["min_mm"] <= diameter_mm <= row["max_mm"]:
                window_match = row
                break

    if not flip_meta and not window_match:
        return None
    return {
        "flip_type": flip_meta,
        "window_fit": window_match,
        "pvc_risk": bool(flip_meta and flip_meta.get("pvc_risk")),
        "preservation_alert": flip_meta.get("preservation_alert") if flip_meta else None,
        "binder_recommendation": (
            "12-pocket archival 2.5x2.5 page"
            if window_match and window_match["frame_size"] == "2.5x2.5"
            else "20-pocket archival PVC-free 2x2 binder page or 2x2 double-row box"
        ),
    }


def _recommend_bar_fit(
    series: str = "",
    weight_value: float | Decimal | None = None,
    weight_unit: str = "OZ_T",
    metal_type: str = "",
    thickness_mm: float | None = None,
    is_sealed_assay: bool = False,
    holder_type: str = "",
) -> dict[str, Any]:
    """Recommend rectangular/square bar capsules and bar holders."""
    s_upper = (series or "").upper()
    ht_upper = (holder_type or "").upper()
    m_upper = (metal_type or "").upper()
    w_val = float(weight_value) if weight_value is not None else 0.0
    wu = (weight_unit or "OZ_T").upper()

    # Assay cards & CombiBar sheets take precedence
    if "COMBIBAR" in s_upper or "COMBI" in s_upper or ht_upper == "COMBIBAR_SHEET":
        return {
            "item_type": "BAR",
            "bar_capsule_fit": None,
            "bar_holder": BAR_HOLDER_CATALOG["COMBIBAR_SHEET"],
            "is_sealed_assay": True,
            "recommended_capsule_code": "CombiBar Protective Sheet",
        }
    if is_sealed_assay or ht_upper == "ASSAY_CARD" or "CERTIPAMP" in s_upper or "ASSAY" in s_upper:
        return {
            "item_type": "BAR",
            "bar_capsule_fit": None,
            "bar_holder": BAR_HOLDER_CATALOG["ASSAY_CARD"],
            "is_sealed_assay": True,
            "recommended_capsule_code": "Assay Card Sleeve (54x85mm)",
        }

    # Stacker / Poured Loaf detection (too thick for standard minted capsules)
    is_thick_loaf = any(k in s_upper for k in ("STACKER", "POURED", "LOAF")) or (
        thickness_mm is not None and thickness_mm > 8.5
    )
    if is_thick_loaf:
        return {
            "item_type": "BAR",
            "bar_capsule_fit": None,
            "bar_holder": BAR_HOLDER_CATALOG["STACKER_POUCH"],
            "is_sealed_assay": False,
            "recommended_capsule_code": "Stacker / Loaf Pouch (No Minted Capsule)",
        }

    matched_cap = None
    if "GEIGER" in s_upper and (abs(w_val - 1.0) < 0.05 and wu == "OZ_T"):
        matched_cap = next((c for c in BAR_CAPSULE_TABLE if c["key"] == "GEIGER_1OZ_SQUARE"), None)
    elif wu == "G":
        for row in BAR_CAPSULE_TABLE:
            if row.get("weight_g") and abs(w_val - row["weight_g"]) < 0.2:
                matched_cap = row
                break
    elif wu == "OZ_T":
        for row in BAR_CAPSULE_TABLE:
            if row.get("weight_ozt") and abs(w_val - row["weight_ozt"]) < 0.05:
                if row.get("metal") and m_upper and row["metal"] != m_upper:
                    continue
                if row["key"] == "GEIGER_1OZ_SQUARE":
                    continue
                matched_cap = row
                break

    holder = BAR_HOLDER_CATALOG["BAR_TUBE"] if abs(w_val - 1.0) < 0.05 and wu == "OZ_T" and m_upper == "SILVER" else BAR_HOLDER_CATALOG["BAR_FLIP"]
    return {
        "item_type": "BAR",
        "bar_capsule_fit": matched_cap,
        "bar_holder": holder,
        "is_sealed_assay": False,
        "recommended_capsule_code": matched_cap["capsule"] if matched_cap else holder["label"],
    }


def recommend_storage_fit(
    category: str = "COIN",
    diameter_mm: float | Decimal | None = None,
    series: str = "",
    thickness_pt: int | None = None,
    grading_service: str = "NONE",
    item_type: str | None = None,
    point_thickness: int | None = None,
    thickness_mm: float | None = None,
    holder_type: str = "",
    holder_material: str = "",
    weight_value: float | Decimal | None = None,
    weight_unit: str = "OZ_T",
    metal_type: str = "",
    is_sealed_assay: bool = False,
) -> dict[str, Any]:
    """Provide deterministic capsule, flip, bar-holder, tube, toploader, and slab fit suggestions."""
    cat = (item_type or category or "COIN").upper()
    srv = (grading_service or "NONE").upper()
    pt = point_thickness if point_thickness is not None else thickness_pt
    s_upper = (series or "").upper()

    # Graded slab dimension lookup (including oversized variants)
    if srv != "NONE" and srv in GRADED_SLAB_DIMENSIONS:
        slab_key = srv
        if srv in ("PCGS", "NGC") and (
            (diameter_mm is not None and float(diameter_mm) > 45.0)
            or any(k in s_upper for k in ("5 OZ", "10 OZ", "KILO", "ATB"))
        ):
            slab_key = f"{srv}_OVERSIZED"
        return {
            "is_graded_slab": True,
            "slab_dimensions": GRADED_SLAB_DIMENSIONS[slab_key],
            "storage_recommendation": f"Store in standard {slab_key} slab storage box or vault safe slot.",
        }

    # Banknote / Paper recommendations
    if cat == "PAPER":
        return {
            "item_type": "PAPER",
            "sleeve_recommendation": "Mylar / PVC-Free Currency Sleeve (Semi-Rigid)",
            "holder_recommendation": "Semi-Rigid Currency Holder (Large or Modern US size)",
            "currency_sleeve": {"size": "Modern / Large US Currency Sleeve"},
        }

    # Trading Card recommendations
    if cat == "CARD":
        pt_val = pt or 35
        matched_pt = None
        for row in CARD_THICKNESS_PT_TABLE:
            if pt_val <= row["point_size"]:
                matched_pt = row
                break
        matched_pt = matched_pt or CARD_THICKNESS_PT_TABLE[-1]
        return {
            "card_point_size": matched_pt["point_size"],
            "sleeve_recommendation": matched_pt["sleeve_type"],
            "holder_recommendation": matched_pt["toploader"],
            "card_types": matched_pt["card_types"],
            "standard_card_dimensions": "2.5 in x 3.5 in (63.5 mm x 88.9 mm)",
            "protection": {
                "toploader_size": f"{matched_pt['point_size']}pt",
                "sleeve_type": matched_pt["sleeve_type"],
                "holder_type": matched_pt["toploader"],
            },
        }

    # Bar capsule & holder recommendations
    if cat == "BAR":
        return _recommend_bar_fit(
            series=series,
            weight_value=weight_value,
            weight_unit=weight_unit,
            metal_type=metal_type,
            thickness_mm=thickness_mm,
            is_sealed_assay=is_sealed_assay,
            holder_type=holder_type,
        )

    # Coin / Bullion recommendations (thickness-aware + multi-brand + 2x2 flip)
    d_val = float(diameter_mm) if diameter_mm is not None else None
    t_val = float(thickness_mm) if thickness_mm is not None else None
    matched_capsule = None
    is_deep_well = False

    if d_val is not None:
        needs_deep_well = (t_val is not None and t_val > 3.6) or d_val > 40.6 or any(
            k in s_upper for k in ("2 OZ", "5 OZ", "10 OZ", "KILO", "HIGH RELIEF", "QUEEN'S BEAST", "QUEENS BEAST")
        )
        if needs_deep_well:
            for cap in DEEP_WELL_CAPSULE_TABLE:
                if cap["min_mm"] <= d_val <= cap["max_mm"]:
                    matched_capsule = cap
                    is_deep_well = True
                    break
        if matched_capsule is None:
            for cap in AIR_TITE_CAPSULE_TABLE:
                if cap["min_mm"] <= d_val <= cap["max_mm"]:
                    matched_capsule = cap
                    break

    lighthouse_match = None
    quadrum_match = None
    if d_val is not None:
        for row in LIGHTHOUSE_CAPS_TABLE:
            if row["min_mm"] <= d_val <= row["max_mm"]:
                lighthouse_match = row
                break
        for row in QUADRUM_INTERCEPT_TABLE:
            if row["min_mm"] <= d_val <= row["max_mm"]:
                if t_val is None or t_val <= row["max_thickness_mm"]:
                    quadrum_match = row
                    break

    tube_od_family = None
    if matched_capsule and matched_capsule.get("tube_family"):
        tube_od_family = AIR_TITE_TUBE_OD_MAP.get(matched_capsule["tube_family"])

    # Mint tube recommendations
    matched_tube = None
    for tube_key, tube_data in MINT_TUBE_CAPACITIES.items():
        if tube_key.replace("_", " ") in s_upper:
            matched_tube = tube_data
            break

    air_tite = (
        {
            "model": matched_capsule["direct_fit"],
            "ring_model": matched_capsule["ring_model"],
            "examples": matched_capsule["examples"],
            "is_deep_well": is_deep_well,
        }
        if matched_capsule
        else None
    )

    flip_fit = _recommend_flip_fit(d_val, holder_type=holder_type, holder_material=holder_material)

    return {
        "diameter_mm": d_val,
        "thickness_mm": t_val,
        "capsule_fit": matched_capsule,
        "air_tite_capsule": air_tite,
        "multi_brand_capsules": {
            "air_tite": air_tite,
            "lighthouse_caps": lighthouse_match,
            "quadrum_intercept": quadrum_match,
        },
        "tube_od_family": tube_od_family,
        "mint_tube_fit": matched_tube,
        "flip_fit": flip_fit,
        "pvc_risk": bool(flip_fit and flip_fit.get("pvc_risk")),
        "recommended_capsule_code": matched_capsule["direct_fit"] if matched_capsule else "Custom Ring",
    }
