# Design: Complete Numismatic Holder, Fractional Metal, and US Mint Corpus

## Context

See `proposal.md` for motivation and scope, and `specs/` for behavioral requirements. Today, holder/capsule lookup (`storage_fit.py`), slab generation/tiering (`grading.py`, `value_drivers.py`), fractional bullion normalization (`fractional_metal.py`), and static numismatic packs (`fixtures/reference/packs/numismatics/`) are split between Python dictionaries and JSON packs seeded via `seed_static_reference`. Existing callers (API endpoints, Vision intake, hydration, valuation, and UI) expect backward-compatible keys in `recommend_storage_fit()` and `StaticNumismaticSpec` records.

## Goals / Non-Goals

**Goals:**
- Keep all new holder, capsule, bar, flip, slab, and catalog lookups deterministic and offline-first (zero external API or AI tokens).
- Preserve backward compatibility on existing `recommend_storage_fit()` return keys (`air_tite_capsule`, `capsule_fit`, `mint_tube_fit`, `slab_dimensions`, `card_point_size`, `currency_sleeve`) while adding new structured fields (`flip_fit`, `pvc_risk`, `bar_capsule_fit`, `bar_holder`, `multi_brand_capsules`, `tube_od_family`).
- Store date/mint-mark US Mint series, fractional manufacturer offerings, Silver Proof Sets, OGP, and World LMU/Sovereign gold in versioned JSON packs under `fixtures/reference/packs/numismatics/` so `seed_static_reference` upserts them cleanly by `ref_key`.
- Surface PVC-flip preservation alerts and bar/capsule/holder storage-fit details in the existing web and mobile item detail views.

**Non-Goals:**
- Live price-guide scraping or storing third-party licensed pricing grids inside static packs (facts/specs/premium-tier metadata only).
- Breaking changes to `CollectionItem` database schema where `attributes` JSON or existing fields can hold holder/packaging metadata cleanly.

## Decisions

### 1. Backward-Compatible Storage-Fit Extension (`storage_fit.py`)
- **Decision:** Extend `recommend_storage_fit()` with optional `holder_type`, `holder_material`, `length_mm`, `width_mm`, `weight_value`, `weight_unit`, `is_sealed_assay`, and `series` inputs. Add `BAR_CAPSULE_TABLE`, `BAR_HOLDER_CATALOG`, `FLIP_2X2_WINDOW_TABLE`, `PLASTIC_FLIP_TYPES`, `LIGHTHOUSE_CAPS_TABLE`, `QUADRUM_INTERCEPT_TABLE`, `DEEP_WELL_CAPSULE_TABLE`, and `AIR_TITE_TUBE_OD_MAP`.
- **Rationale:** Existing tests and API serializers read `air_tite_capsule` and `recommended_capsule_code`; keeping those keys intact while adding `multi_brand_capsules`, `bar_capsule_fit`, `bar_holder`, and `flip_fit` avoids breaking existing consumers.
- **Alternative Considered:** Creating a separate `recommend_bar_fit()` endpoint. Rejected because `CollectionItem` detail already calls a single storage-fit helper.

### 2. Holder & PVC-Risk Persistence via `attributes` + Deterministic Enrichment
- **Decision:** Store `holder_type` (`CARDBOARD_2X2`, `PLASTIC_2X2_PVC`, `PLASTIC_2X2_MYLAR`, `COIN_CAPSULE`, `BAR_CAPSULE`, `ASSAY_CARD`, `SLAB`, `OGP`, `LOOSE`), `holder_material` (`CARDBOARD_MYLAR`, `PVC`, `MYLAR`, `ACRYLIC`, `NONE`), `pvc_risk` (boolean), and `is_sealed_assay` (boolean) in `CollectionItem.attributes` (surfaced in `ItemOut` / item detail API), populated by Vision/OCR and user edits.
- **Rationale:** Avoids risky schema migrations across SQLite/Postgres while making preservation alerts immediately available to web (`frontend/src/`) and mobile (`mobile/src/`).

### 3. Fractional Manufacturer & Sovereign Offering Taxonomy (`fractional_metal.py` + `bullion_and_hallmarks.json`)
- **Decision:** Add `FRACTIONAL_MANUFACTURERS` registry in `fractional_metal.py` mapping manufacturer/offering patterns (`VALCAMBI_COMBIBAR`, `PAMP_MULTIGRAM`, `GEIGER_SQUARE`, `MONARCH_POURED`, `SCOTTSDALE`, `SUNSHINE_SI`, `GSM`, `PYROMET_CARD`, `KARATBARS`, `NOVELTY_MICRO`) with `premium_tier`, `form_factor`, and `breakaway_rules`. Add year-aware Panda gram vs. troy-oz resolution (`year >= 2016` → grams) and sovereign fractionals in `bullion_and_hallmarks.json`.
- **Rationale:** Keeps regex/OCR normalization deterministic while letting valuation distinguish high-premium Swiss/Perth fractionals from novelty micro-gold.

### 4. US Mint 1792–Present & World Packs (`fixtures/reference/packs/numismatics/`)
- **Decision:** Organize new US Mint and world packs by era/series (`us_early_copper_1793_1857.json`, `us_early_silver_bust_1794_1839.json`, `us_seated_liberty_full.json`, `us_minor_2c_3c_shield_v.json`, `us_trade_dollars.json`, `us_pre1933_gold.json`, `us_classic_commemoratives.json`, `us_modern_commemoratives.json`, `us_modern_quarters_2022_2026.json`, `us_innovation_dollars.json`, `us_platinum_palladium_buffalo.json`, `us_silver_proof_sets_ogp.json`, `world_lmu_sovereign_gold.json`, `world_constitutional_silver.json`) and register all in `manifest.json`.
- **Rationale:** Matches existing `manifest.json` + `seed_static_reference` architecture; each pack can be validated independently for unique `ref_key` and non-zero `fine_troy_oz` / physical specs.

### 5. Vision/OCR & Cropping for Double-Pocket Flips, Assay Cards, and `Details` Slabs
- **Decision:** Update `image_processing.py` 2×2 heuristics to detect side-by-side double-pocket plastic flips (centering circular coin crop on the coin pocket rather than the paper insert pocket), update `ocr.py` to parse 2×2 collector shorthand (`grade`, `VAM`, `FS`, `cost`) into structured hints without polluting `denomination`/`purity`, and update `services.py` prompt rules + `grading.py` to preserve `Details`/`Genuine` designations separately from numeric grades.
- **Rationale:** Directly prevents double-pocket paper tags from being misclassified as banknotes or overriding coin specs.

## Risks / Trade-offs

- **Pack size & seed/test runtime** → Keep packs modular by series/era and run `seed_static_reference` idempotently via `ref_key` upserts so startup/test fixtures stay fast.
- **False-positive PVC flip warnings from photos** → Treat Vision PVC detection as advisory (`pvc_risk=True` with `"Verify flip stiffness: soft/cloudy vinyl contains PVC; stiff crinkly Mylar is safe"`) and allow users to dismiss or mark `holder_material="MYLAR"`.
- **Pre-1933 gold & early US coin counterfeit sensitivity** → Pair new `us_pre1933_gold.json` and `us_trade_dollars.json` entries with `is_high_counterfeit_risk=True` and expanded `HIGH_RISK_COUNTERFEITS` diagnostics.

## Migration Plan

1. Add reference data modules & JSON packs; register in `manifest.json`.
2. Run `seed_static_reference` to upsert new `StaticNumismaticSpec` rows; verify `static-reference-completeness` thresholds.
3. Update `recommend_storage_fit()`, `grading.py`, `authentication.py`, `fractional_metal.py`, and Vision/OCR/cropping.
4. Surface PVC alerts and expanded storage-fit details in web and mobile item detail views.
5. Rollback is safe: new pack rows are additive by `ref_key`, and new `recommend_storage_fit()` / `attributes` keys are purely additive.
