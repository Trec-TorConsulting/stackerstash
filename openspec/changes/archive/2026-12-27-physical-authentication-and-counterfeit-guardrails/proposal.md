# Proposal

## Why

High-end counterfeits (tungsten-core gold bars/eagles, added mintmarks on 1909-S VDB / 1916-D / 1893-S, plated 1943 cents, and cast Trade Dollars) require deterministic physical verification against official mint tolerances. Currently, `CollectionItem` lacks indexed authentication summary columns (causing N+1 `.exists()` queries in `list_items` via `_item_physically_verified`), `PhysicalVerificationLog` lacks `Meta.indexes`, `dry_weight_g`/`wet_weight_g`/`sg_method`, `magnetic_response`, and multi-mode `f1_hz`/`f2_hz`/`f3_hz` fields, and `POST /items/{id}/verifications` blindly trusts client-supplied `passed`. Worse, three contradictory acoustic ping tables exist across `authentication.py` (fake 2× harmonic ratios), `coinPingProfiles.ts` (also listing Chinese Silver Pandas as `31.103g` instead of `30.00g` since 2016), and `Inputs/` Part 7 (with two column-shifted bullion rows), Web's SG calculator assumes suspended weight (`dry / (dry - wet)`) without guiding pocket-scale tared-water-cup users (`dry / displaced`), `POST /items/{id}/verifications` is paywalled behind `PLUS`, and Mobile only logs a bare weight number.

## What Changes

- **Indexed per-item physical auth summary (`CollectionItem`):** Add `physical_auth_status` (`UNVERIFIED` | `PASSED` | `WARNING` | `FAILED`), `last_verified_at`, `measured_weight_g`, `measured_diameter_mm`, `measured_thickness_mm`, `measured_sg`, `measured_ping_hz`, `magnetic_response` (`UNKNOWN` | `NON_MAGNETIC` | `DIAMAGNETIC_SLIDE` | `WEAKLY_MAGNETIC` | `STRONGLY_MAGNETIC`), `weight_tolerance_g`, `specific_gravity_target`, and `ping_frequency_hz_target` with composite indexes `(workspace, physical_auth_status)`, `(workspace, last_verified_at)`, and `(workspace, magnetic_response)`, eliminating the N+1 `_item_physically_verified()` query.
- **Extended `PhysicalVerificationLog` & server-side tolerance evaluator:** Add `dry_weight_g`, `wet_weight_g`, `sg_method` (`TARED_WATER_CUP` | `SUSPENDED_WEIGHT`), `magnetic_response`, `f1_hz`, `f2_hz`, `f3_hz`, `reed_count_measured`, `evaluated_tolerance_details` (JSON), and indexes on `(item, passed)` and `(workspace, -created_at)`. Compute pass/warning/fail server-side against catalog tolerances instead of trusting client `passed`.
- **Single physically accurate acoustic ping & physical spec dataset:** Reconcile `authentication.py`, `coinPingProfiles.ts`, and `counterfeit_diagnostics.json` into one verified multi-mode flexural resonance table `(f1, f2, f3)` (real circular-plate vibration modes, not 2× harmonics), fix 2016+ Chinese Silver Panda weight (`30.00g`), fix shifted `DIAG_BUL_BRITANNIA_AU` and `DIAG_BUL_GEIGER_BAR` rows, and standardize 90% silver SG (`10.31 ± 0.12`).
- **Dual Specific Gravity calculator (Web & Mobile):** Default to `TARED_WATER_CUP` (`dry_g / water_displaced_g`) with step-by-step instructions and also support `SUSPENDED_WEIGHT` (`dry_g / (dry_g - submerged_g)`).
- **Dynamic item-driven Verification Lab & non-paywalled counterfeit safety:** Drive Web and Mobile Verification Lab from the item's actual catalog specs (not just 10 hardcoded profiles), add edge/reed-count + magnet-slide checks, reference audio tone playback, and inline key-date counterfeit diagnostic cards (`1909-S VDB`, `1914-D`, `1916-D`, `1893-S`, `1932-D/S`, `1943 Copper`, `1955 DDO`, Trade Dollar, Pre-1933 Gold). Make local calculators, tolerance specs, and counterfeit callouts free/offline for all tiers, with generous persisted verification status access (no safety paywall).
- **Phased Mobile parity:** Phase 1 delivers SG, caliper/weight/thickness/edge/magnet checks, reference audio tone playback, server-verified tolerances, and counterfeit diagnostic cards on iOS/Android; Phase 2 delivers native PCM microphone FFT acoustic ping capture.

## Capabilities

### Modified Capabilities
- `physical-authenticity-verification`: Reconcile acoustic ping and physical tolerance data, add dual SG modes, server-side deterministic evaluation, dynamic item-driven lab, free/offline counterfeit guardrails, and phased Mobile parity.
- `catalog-inventory`: Add denormalized indexed physical-authentication summary columns on `CollectionItem`, composite indexes, SQL filter/sort support, and eliminate the N+1 verification query.

## Impact

- **Backend:** `backend/apps/catalog/models.py` + migration, `backend/apps/verification/models.py` + migration, `backend/apps/verification/api.py`, `backend/apps/catalog/api.py`, `backend/apps/catalog/reference_data/authentication.py`, `backend/apps/catalog/reference_data/constants.py`, new `backend/apps/verification/evaluator.py`.
- **Web PWA (`frontend/`):** `VerificationLabPanel.tsx`, `VerificationLabPage.tsx`, `NumismaticSpecsCard.tsx`, `coinPingProfiles.ts`, `acousticPing.ts`, `verificationApi.ts`, `api.ts`.
- **Native Mobile (`mobile/`):** `parityScreens.tsx`, `parityApi.ts`, `ItemDetailScreen.tsx`, `itemSpecs.ts`, new `VerificationLabScreen` / native audio FFT module (Phase 2).
- **Portability:** Typed Postgres/SQLite columns and composite indexes mirror 1:1 with `api-ts/` Drizzle schema.
