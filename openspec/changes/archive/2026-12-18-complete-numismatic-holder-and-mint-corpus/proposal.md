# Proposal: Complete Numismatic Holder, Fractional Metal, and US Mint Corpus

## Why

Stacker Stash currently has deep coverage for 20th-century US silver/clad circulating coins and basic 1 oz sovereign bullion, but has critical knowledge gaps in eight areas: cardboard 2×2 flips, plastic 2×2 flips (PVC vs. archival Mylar), full grading slab generations/dimensions/Details labels, thick/oversized coin capsules and non-Air-Tite brands, bar capsules, bar holders/assay cards, fractional metal manufacturers and offerings, and US Mint coinage from 1792–1915, pre-1933 gold, and 2022–2026 series (plus world LMU/sovereign gold, 2019+ `.999` silver proof sets, OGP packaging, and expanded ping/counterfeit diagnostics). Closing these gaps eliminates broken `BAR` and thick-coin storage recommendations, prevents PVC-damage blind spots, stops Vision/OCR from misreading double-pocket flip inserts or gram-denominated fractionals, and brings offline-first identification and melt/premium accuracy to the full US Mint and bullion ecosystem.

## What Changes

- **Holders, Flips, Capsules & Slabs (`storage_fit.py`, `grading.py`, `value_drivers.py`, `cert_patterns.py`, `ItemDetailPage` / mobile item detail):**
  - Add cardboard 2×2 flip window-size mappings (`17.9mm`–`40mm`), 1.5×1.5 / 2×2 / 2.5×2.5 sizes, and binder/box storage recommendations.
  - Add plastic 2×2 flip taxonomy distinguishing damaging soft PVC/vinyl flips from archival Mylar/PET (`Saflip`, `Guardhouse`, `Lighthouse`), triggering a non-blocking PVC preservation alert in the item UI.
  - Expand `recommend_storage_fit()` to support thickness-aware coin capsules (including 2 oz high-relief/deep-well, 5 oz ATB, 10 oz, 1 kg), Lighthouse `CAPS`/`Quadrum`/`Intercept` systems, Air-Tite capsule tube outer-diameter compatibility, rectangular/square bar capsules (1 g–100 oz, Geiger square), and bar holders (CertiPAMP/CertiCard assay blisters, CombiBar sheets, bar tubes, stacker/loaf pouches).
  - Expand slab dimensions, generation patterns, and label semantics to cover `CACG`, `ANACS` (including Soapbox), `ICG`, `PCGS Banknote`, `HGA`, `CSG`, oversized/thick coin & card slabs, full PCGS/NGC generation timelines, Sample Slabs, and `Details` / `Genuine` non-numeric grade handling.
- **Fractional Metals & Manufacturers (`fractional_metal.py`, `bullion_and_hallmarks.json`, valuation):**
  - Add structured manufacturer/offering metadata and premium tiers for private & specialty fractionals (`Valcambi CombiBar`, `PAMP Multigram`, `Geiger Square`, `Monarch Precious Metals`, `Scottsdale Mint`, `Sunshine MintMark SI`, `Golden State Mint`, `Pyromet Silver Card`, `Karatbars`, and foreign novelty foil/mini-bars).
  - Add sovereign fractional series: gram-denominated Chinese Pandas (pre-2016 ozt vs. 2016+ grams), Perth Mint Kangaroo/Koala/Kookaburra/Lunar fractionals & 2 oz–1 kg, Austrian Philharmonics, 2008 fractional US Gold Buffalos, and US Platinum/Palladium Eagles.
- **Full US Mint 1792–Today & World/Proof/Auth Gaps (`packs/numismatics/`, `us_circulating.py`, `authentication.py`):**
  - Add full date/mint-mark packs for early US copper/nickel/silver (Half Cents, Large Cents, Flying Eagle, 2¢, 3¢ Silver/Nickel, Half Dimes, Shield/Liberty V Nickels, Bust/Seated Liberty series, Twenty-Cent, Trade Dollars), Pre-1933 US Gold (`$1`, `$2.50`, `$3`, `$4`, `$5`, `$10`, `$20` including `C`/`D`/`O`/`CC` mint marks), Classic & Modern Commemoratives, American Women Quarters (2022–2025), 2026 Semiquincentennial Quarters, American Innovation `$1`, Platinum/Palladium Eagles, and 2021+ Morgan/Peace Dollars.
  - Model US Mint Silver Proof Sets (`1992–2018` 90% Ag vs. `2019–present` `.999` Ag) and OGP/clamshell packaging premiums.
  - Add World LMU/Sovereign Gold (`Sovereign`, `20 Francs`, `50 Pesos`, `100 Corona`, `Ducat`) and pre-1965 world constitutional silver.
  - Expand `PING_FREQUENCIES_HZ` and `HIGH_RISK_COUNTERFEITS` in `authentication.py` (Gold Buffalo, Britannia, Libertad, Philharmonic, Trade Dollar, Pre-1933 Gold).
- **Vision/OCR & UI Integration:**
  - Update Vision prompts, OCR heuristics, and 2×2 cropping to separate double-pocket plastic flip paper inserts from the coin, parse collector shorthand on 2×2s, recognize assay cards/OGP, and surface PVC alerts + capsule/bar-holder fit in web and mobile item views.

## Capabilities

### New Capabilities
- None (all additions extend existing durable capabilities).

### Modified Capabilities
- `server-reference-cache`: Expand static US Mint (1793–present date/mint-mark), fractional metal manufacturer, sovereign/world gold & silver, and OGP/proof-set reference packs.
- `numismatic-specs-enrichment`: Add thickness-aware coin capsules, bar capsules, bar holders, cardboard & plastic 2×2 flip specifications (with PVC-risk preservation alerts), full slab generation/Details taxonomy, and UI storage-fit/alert display.
- `vision-identification`: Distinguish cardboard vs. plastic 2×2 flips, isolate double-pocket flip insert tags, parse 2×2 handwritten notations, and recognize assay cards, OGP, and `Details`/vintage slab generations.
- `physical-authenticity-verification`: Expand acoustic ping frequency profiles and high-risk counterfeit diagnostics to major bullion and pre-1933/Trade Dollar targets.
- `static-reference-completeness`: Update pack manifest and coverage thresholds for the expanded US Mint, fractional, and world bullion packs.

## Impact

- **Backend:** `backend/apps/catalog/reference_data/` (`storage_fit.py`, `grading.py`, `value_drivers.py`, `cert_patterns.py`, `authentication.py`, `constants.py`), `backend/apps/catalog/fractional_metal.py`, `backend/apps/catalog/us_circulating.py`, `backend/apps/catalog/image_processing.py`, `backend/apps/catalog/fixtures/reference/packs/`, `backend/apps/vision/` (`services.py`, `ocr.py`), and `backend/apps/valuation/`.
- **Frontend & Mobile:** Existing item detail and storage-fit panels (`frontend/src/`, `mobile/src/`) to display PVC-flip preservation alerts, capsule/bar-holder recommendations, and 2×2/slab metadata.
- **Tests & Seed:** Reference pack schema/completeness tests, storage-fit unit tests, Vision/OCR regression tests, and `seed_static_reference` sync.
