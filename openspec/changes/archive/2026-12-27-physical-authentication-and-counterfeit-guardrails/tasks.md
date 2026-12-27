# Tasks

## 1. Backend Schema, Indexes & Unified Physical Reference Data

- [x] 1.1 Add denormalized physical-auth summary columns and composite indexes (`(workspace, physical_auth_status)`, `(workspace, last_verified_at)`, `(workspace, magnetic_response)`) to `CollectionItem`, plus migration & backfill from latest `PhysicalVerificationLog` rows.
- [x] 1.2 Extend `PhysicalVerificationLog` with `dry_weight_g`, `wet_weight_g`, `sg_method`, `magnetic_response`, `f1_hz`, `f2_hz`, `f3_hz`, `reed_count_measured`, `evaluated_tolerance_details`, and `Meta.indexes` on `(item, passed)` and `(workspace, -created_at)`.
- [x] 1.3 Reconcile `authentication.py`, `coinPingProfiles.ts`, and `counterfeit_diagnostics.json` into a single canonical multi-mode `(f1, f2, f3)` resonance & physical spec table; fix 2016+ Chinese Panda (`30.00g`), Ag900 SG (`10.31 ± 0.12`), and shifted `DIAG_BUL_BRITANNIA_AU` / `DIAG_BUL_GEIGER_BAR` rows.

## 2. Deterministic Server-Side Evaluator & API

- [x] 2.1 Implement `backend/apps/verification/evaluator.py` (dual-mode SG, wear-adjusted weight tolerance, diameter/thickness/reed count, magnetic response, multi-mode ping check).
- [x] 2.2 Update `POST /items/{id}/verifications` to run server-side evaluation, atomically update `CollectionItem` summary fields, and remove paywall blockage for core counterfeit safety checks.
- [x] 2.3 Replace N+1 `_item_physically_verified()` in `backend/apps/catalog/api.py` with direct column reads and add SQL filter/sort params (`physical_auth_status`, `magnetic_response`, `last_verified_at`).

## 3. Web PWA (`frontend/`)

- [x] 3.1 Replace 10 hardcoded profiles in `coinPingProfiles.ts` and `VerificationLabPanel.tsx` with dynamic item catalog specs + unified resonance table.
- [x] 3.2 Add `TARED_WATER_CUP` / `SUSPENDED_WEIGHT` SG selector with step-by-step instructions, edge/reed-count & magnet-slide inputs, and Web Audio reference tone playback.
- [x] 3.3 Render inline key-date counterfeit diagnostic cards in `NumismaticSpecsCard.tsx` and add `physical_auth_status` filters/badges in `CollectionPage.tsx` / `CollectionFilterModal.tsx`.

## 4. Native Mobile (`mobile/`)

- [x] 4.1 Phase 1: Build full `VerificationLabScreen` embedded in `ItemDetailScreen.tsx` with dual-mode SG calculator, weight/diameter/thickness/reed/magnet inputs, reference target tone playback, server-verified log persistence (offline queueable), and inline counterfeit diagnostic cards.
- [x] 4.2 Phase 2: Implement native PCM audio capture + FFT peak extraction matching the canonical `(f1, f2, f3)` resonance table.

## 5. Verification

- [x] 5.1 Add backend tests for dual SG math, server-side pass/warning/fail override, 2016+ Panda weight, unified ping table consistency, zero N+1 queries on `list_items`, and migrations/backfill.
- [x] 5.2 Add frontend Vitest and mobile Jest tests for SG rig modes, counterfeit cards, reference tone trigger, and offline calculation.
- [x] 5.3 Document Postgres/Drizzle schema mappings for `api-ts/` parity.
