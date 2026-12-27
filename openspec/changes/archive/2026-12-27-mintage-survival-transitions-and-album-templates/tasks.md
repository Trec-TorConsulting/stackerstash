# Tasks

## 1. Backend Schema, Backfill & Transition Fixes

- [x] 1.1 Add `key_date_tier`, `survival_estimate_total`, `survival_estimate_ms65`, `cert_population`, `cert_population_higher`, and `transition_variant` columns plus composite workspace indexes (`(workspace, mintage)`, `(workspace, is_key_date)`, `(workspace, key_date_tier)`, `(workspace, survival_estimate_ms65)`, `(workspace, year, mint_mark)`, `(workspace, series)`) on `CollectionItem`, and backfill `cert_population`/`cert_population_higher` from `attributes` JSON.
- [x] 1.2 Add `survival_estimate_total`, `survival_estimate_ms65`, and `key_date_tier` to `StaticNumismaticSpec`, and `slot_tier` to both `RegistrySlot` and `CollectionPackSlot`.
- [x] 1.3 Fix `detect_transition_year_metal` in `constants.py` and `spot_checks.py` for `1943` steel cent, `1942-P` dual-composition nickel, and `1979-P` SBA Wide vs. Narrow Rim.
- [x] 1.4 Fix Goldback denominations in `collection_completeness.py` (`1/4, 1/2, 1, 2, 5, 10, 25, 50, 100` — remove `20`).

## 2. Unified Canonical Set-Template Source

- [x] 2.1 Repair all 8–9 column-shifted rows and `"2000-P Cheerios"` in collector set definitions and unify `RegistryTemplate` and `CollectionPack` seeding onto a single idempotent loader.
- [x] 2.2 Expand `dansco-7070-us-type-set` to 76 core slots and add Whitman Lincoln Cent folders (`1909–1940`, `1941–1974`) with `slot_tier` tags.

## 3. Web PWA (`frontend/`)

- [x] 3.1 Display original mintage vs. survival estimates (`total` / `MS-65`), conditional rarity ratio, and live cert population in `NumismaticSpecsCard.tsx` and `ScanDetailsForm.tsx` with `transition_variant` selector.
- [x] 3.2 Show `Key Date`, `Semi-Key`, and `Common` badges on empty slots in `AlbumsPage.tsx`, and add `key_date_tier` / `mintage` / `survival_estimate_ms65` filter and sort options to `CollectionFilterModal.tsx`.

## 4. Native Mobile (`mobile/`)

- [x] 4.1 Upgrade `AlbumsScreen` (`parityScreens.tsx`) to full parity: official template picker, slot grid with Key Date vs. Common badges, auto-match, What-If upgrade simulator, and Want-List push.
- [x] 4.2 Add `collection_completeness` started-set gaps to `ReportsScreen.tsx` and display mintage vs. survival + transition alerts in `itemSpecs.ts` / `ScanReviewScreen.tsx`.

## 5. Verification

- [x] 5.1 Add backend tests for `1943` steel cent, `1942-P` nickel dual-comp, `1979` SBA Wide/Narrow Rim, Goldback `25` slot, 76-slot Dansco 7070, uncorrupted collector set rows, cert-pop backfill, and indexed filtering/sorting.
- [x] 5.2 Add frontend Vitest and mobile Jest tests for survival vs. mintage display, slot tier badges, Mobile AlbumsScreen, and Mobile ReportsScreen completeness.
- [x] 5.3 Document Postgres/Drizzle schema mappings for `api-ts/` parity.
