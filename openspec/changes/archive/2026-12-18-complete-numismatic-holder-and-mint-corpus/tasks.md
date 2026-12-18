# Tasks

## 1. Holders, Flips, Coin Capsules, Bar Capsules, and Bar Holders

- [x] 1.1 Add `FLIP_2X2_WINDOW_TABLE` (cardboard 1.5x1.5, 2x2, 2.5x2.5 window diameters and binder/box fit) and `PLASTIC_FLIP_TYPES` (archival Mylar/PET `Saflip`/`Guardhouse` vs. soft `PVC`/vinyl with `pvc_risk=True`) to `backend/apps/catalog/reference_data/storage_fit.py`, with unit tests verifying window mapping and PVC risk flags.
- [x] 1.2 Extend coin capsule tables in `storage_fit.py` with `thickness_mm`-aware matching, deep-well/high-relief and oversized capsules (2 oz, 5 oz ATB, 10 oz, 1 kg), Lighthouse `CAPS`, `Quadrum`/`Intercept` tables, and `AIR_TITE_TUBE_OD_MAP`, verified by unit tests for 2 oz thick coins and tube OD matching.
- [x] 1.3 Add `BAR_CAPSULE_TABLE` (1 g–100 oz rectangular minted capsules + Geiger square capsules) and `BAR_HOLDER_CATALOG` (CertiPAMP/CertiCard assay blisters, CombiBar sheets, bar tubes, stacker/loaf pouches) and wire `category="BAR"` in `recommend_storage_fit()`, verified by unit tests for 1 oz, 10 oz minted vs. stacker loaf, and Geiger square bars.

## 2. Grading Slabs, Dimensions, Generations, and Details Semantics

- [x] 2.1 Expand `GRADED_SLAB_DIMENSIONS` in `storage_fit.py` to cover `CACG`, `ANACS` (Soapbox & modern), `ICG`, `PCGS_BANKNOTE`, `HGA`, `CSG`, and oversized/thick coin & card slabs, verified by unit tests.
- [x] 2.2 Expand `_SLAB_GENERATION_PATTERNS` and `Details`/`Genuine`/Sample Slab parsing in `backend/apps/catalog/reference_data/grading.py` and `value_drivers.py` (full PCGS Gen 1–6+, NGC Gen 1–6+/EdgeView, ANACS Soapbox) and guard valuation against applying straight-grade MS/PF premiums to `Details` slabs, verified by unit and valuation tests.

## 3. Fractional Metals & Manufacturers

- [x] 3.1 Add `FRACTIONAL_MANUFACTURERS` registry in `backend/apps/catalog/fractional_metal.py` (Valcambi CombiBar, PAMP Multigram, Geiger Square, Monarch, Scottsdale, Sunshine, GSM, Pyromet, Karatbars, and novelty micro-gold) with offering/form-factor and premium-tier metadata, verified by unit tests.
- [x] 3.2 Add year-aware Chinese Panda gram vs. troy-oz normalization (`year >= 2016` → 1 g, 3 g, 8 g, 15 g, 30 g) and sovereign fractionals (Perth Mint, Austrian Philharmonic, 2008 Gold Buffalo, US Platinum/Palladium Eagles) to `fractional_metal.py` and `bullion_and_hallmarks.json`, verified by matcher tests.

## 4. Full US Mint 1792–Today, Silver Proof Sets, OGP, and World Bullion Packs

- [x] 4.1 Create early US Mint date/mint-mark packs under `backend/apps/catalog/fixtures/reference/packs/numismatics/` (`us_early_copper_1793_1857.json`, `us_early_silver_bust_1794_1839.json`, `us_seated_liberty_full.json`, `us_minor_2c_3c_shield_v.json`, `us_trade_dollars.json`) and verify `seed_static_reference` upserts cleanly with zero `ref_key` collisions.
- [x] 4.2 Create Pre-1933 US Gold (`us_pre1933_gold.json` for $1–$20 including C/D/O/CC mint marks) and Classic & Modern Commemoratives (`us_classic_commemoratives.json`, `us_modern_commemoratives.json`) packs, verified by `match_static_reference` tests.
- [x] 4.3 Create modern US Mint packs (`us_modern_quarters_2022_2026.json` for American Women & 2026 Semiquincentennial Quarters, `us_innovation_dollars.json`, `us_platinum_palladium_buffalo.json`, `us_silver_proof_sets_ogp.json` distinguishing 1992–2018 90% vs. 2019+ `.999` silver and OGP), verified by melt/purity tests.
- [x] 4.4 Create `world_lmu_sovereign_gold.json` (British Sovereign/Half Sovereign, LMU 20 Francs, Mexican 50/20/10/5/2 Pesos, Austrian Ducats/100 Corona) and `world_constitutional_silver.json`, register all new packs in `manifest.json`, and update `static-reference-completeness` thresholds and tests.

## 5. Physical Authenticity & Counterfeit Diagnostics

- [x] 5.1 Expand `PING_FREQUENCIES_HZ` and `HIGH_RISK_COUNTERFEITS` in `backend/apps/catalog/reference_data/authentication.py` to cover Gold Buffalo, Britannia, Libertad, Philharmonic, fractional Gold Eagles, Trade Dollars, Pre-1933 Gold, and key Lincoln/Washington dates, verified by unit tests.

## 6. Vision, OCR, and Cropping Integration

- [x] 6.1 Update `backend/apps/catalog/image_processing.py` and `backend/apps/vision/ocr.py` to separate double-pocket plastic 2x2 paper insert tags from the coin subject and parse collector shorthand (`grade`, `VAM`, `FS`, `cost`) into structured hints without polluting `denomination`/`purity`, verified by cropping/OCR unit tests.
- [x] 6.2 Update `backend/apps/vision/services.py` prompts and post-processing to distinguish cardboard vs. plastic 2x2s (flagging `pvc_risk` on soft PVC flips), recognize sealed assay cards and OGP, and preserve `Details`/`Genuine` slab designations, verified by Vision normalization tests.

## 7. Web and Mobile UI Surfacing

- [x] 7.1 Surface non-blocking PVC-flip preservation alerts and expanded storage-fit details (2x2 window size, thickness-aware capsules, bar capsules/holders, tube OD) on web item detail (`frontend/src/`) and verify component/unit tests pass.
- [x] 7.2 Surface the same PVC-flip preservation alerts and expanded storage-fit details on mobile item detail (`mobile/src/`) and verify Jest tests pass.

## 8. Final Integration Verification

- [x] 8.1 Run `seed_static_reference`, `openspec validate complete-numismatic-holder-and-mint-corpus`, and the full backend/frontend/mobile test suites to confirm all reference packs, storage-fit, Vision/OCR, and UI behaviors pass end-to-end.

## Workflow follow-up

- Review the OpenSpec artifacts and run `/opsx-apply` (or ask to apply `complete-numismatic-holder-and-mint-corpus`) to begin implementation.
- Archive the change via `/opsx-archive` after implementation and verification are complete.
