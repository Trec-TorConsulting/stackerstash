# Proposal

## Why

Serious collectors evaluate conditional rarities by comparing original mintage against surviving populations (and live PCGS/NGC cert populations), watch for transitional-year alloy/variety splits (`1982` cent, `1942-45` war nickels, `1943` steel cent, `1965-70` 40% Kennedy, `1979` SBA Wide/Narrow Rim), and track progress against classic album sets (`Dansco 7070`, Whitman folders, Morgan Dollars). Today:
- `CollectionItem` has unindexed `mintage`, `is_key_date`, `year`, `mint_mark`, and `series`, lacks `key_date_tier`, `survival_estimate_total`, `survival_estimate_ms65`, and `transition_variant`, and buries `cert_population`/`cert_population_higher` inside `attributes` JSON.
- `constants.py` misclassifies `1943` US cents as `COPPER (0.95)` instead of zinc-coated steel, unconditionally marks `1942-P` nickels as 35% silver without flagging the large-`P` mintmark check, and omits the `1979` SBA Wide Rim vs. Narrow Rim alert.
- Three disconnected album/set systems exist (`RegistryTemplate` with a 30-slot `Dansco 7070` stub, `CollectionPack` missing `slot_tier`/`is_key_date`, and `collector_sets.json` with 8–9 column-shifted rows and `"2000-W Cheerios"` instead of `2000-P`).
- `collection_completeness.py` hardcodes a nonexistent `"20 Goldback"` slot instead of `25 Goldback` (`1/4, 1/2, 1, 2, 5, 10, 25, 50, 100`).
- Mobile `AlbumsScreen` is a blank-name stub and `ReportsScreen` omits `collection_completeness`.

## What Changes

- **Indexed per-item mintage, survival & population columns (`CollectionItem`):** Add `key_date_tier` (`COMMON` | `SEMI_KEY` | `KEY_DATE` | `CONDITIONAL_RARITY`), `survival_estimate_total`, `survival_estimate_ms65`, `cert_population` (promoted from `attributes` JSON), `cert_population_higher` (promoted from `attributes` JSON), and `transition_variant`, plus composite workspace indexes on `(workspace, mintage)`, `(workspace, is_key_date)`, `(workspace, key_date_tier)`, `(workspace, survival_estimate_ms65)`, `(workspace, year, mint_mark)`, and `(workspace, series)`.
- **Reference schema parity:** Add `survival_estimate_total`, `survival_estimate_ms65`, and `key_date_tier` on `StaticNumismaticSpec`; keep static survival estimates strictly clean-room while populating `cert_population`/`cert_population_higher` exclusively from authorized live cert hydration.
- **Canonical unified set-template source:** Unify `RegistryTemplate` (`apps/registry`) and `CollectionPack` (`apps/catalog`) onto a single normalized CSV/YAML-seeded template source with `slot_tier` (`KEY_DATE` | `SEMI_KEY` | `COMMON` | `VARIETY`) on both `RegistrySlot` and `CollectionPackSlot`. Expand `Dansco 7070` to the full 76 core slots, add Whitman Lincoln Cent folders (1909–1940, 1941–1974), and repair all 8–9 column-shifted rows in `collector_sets.json` plus `"2000-P Cheerios"`.
- **Transition-year & Goldback bug fixes:** Fix `1943` steel cent (`STEEL`), add dual-composition prompt for `1942-P` nickels, add `1979` SBA Wide Rim (Near Date) vs. Narrow Rim alert, and fix `collection_completeness.py` Goldback slots (`1/4, 1/2, 1, 2, 5, 10, 25, 50, 100` — removing `20`).
- **Web & Mobile parity:** Surface survival vs. original mintage and conditional-rarity ratio indicators, Key Date vs. Common Date badges on empty album slots, full Mobile `AlbumsScreen` (templates, slot grid, auto-match, What-If, key-date stars), and Mobile `ReportsScreen` `collection_completeness` section.

## Capabilities

### Modified Capabilities
- `collection-completeness`: Unify template seeding with `RegistryTemplate`, add `slot_tier` (`KEY_DATE` | `SEMI_KEY` | `COMMON` | `VARIETY`) on `CollectionPackSlot`, fix Goldback denominations (`25`, not `20`), and expose completeness on Mobile `ReportsScreen`.
- `registry-albums-and-wantlists`: Expand `Dansco 7070` to 76 core slots, add Whitman Lincoln Cent folders and repaired collector set definitions, badge empty slots as Key Date vs. Common Date, and implement full Mobile `AlbumsScreen` parity.
- `catalog-inventory`: Add indexed `key_date_tier`, `survival_estimate_total`, `survival_estimate_ms65`, `cert_population`, `cert_population_higher`, and `transition_variant` columns plus composite indexes on `mintage`, `is_key_date`, `year`/`mint_mark`, and `series`.

## Impact

- **Backend:** `backend/apps/catalog/models.py` + migration/backfill, `backend/apps/catalog/reference_models.py`, `backend/apps/catalog/collection_models.py`, `backend/apps/catalog/collection_completeness.py`, `backend/apps/catalog/reference_data/constants.py`, `backend/apps/catalog/spot_checks.py`, `backend/apps/registry/models.py`, `backend/apps/registry/seed_data.py`, `backend/apps/registry/engine.py`.
- **Web PWA (`frontend/`):** `NumismaticSpecsCard.tsx`, `ScanDetailsForm.tsx`, `AlbumsPage.tsx`, `CollectionPage.tsx`, `CollectionFilterModal.tsx`.
- **Native Mobile (`mobile/`):** `AlbumsScreen` (`parityScreens.tsx`), `ReportsScreen.tsx`, `itemSpecs.ts`, `FilterModal.tsx`.
