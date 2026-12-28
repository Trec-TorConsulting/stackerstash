# Tasks

## 1. Backend API-First Contracts

- [x] 1.1 Add `POST /api/v1/catalog/items/check-duplicate` in `backend/apps/catalog/api.py` reusing `normalize_serial_for_compare` and canonical `CARD` title-scoping rules (checking `cert_number`, `serial_number`, `assay_serial`, and optional `exclude_item_id`), with pytest tests verifying normalized bar serials, `assay_serial` cross-checks, and non-matching card titles pass.
- [x] 1.2 Enrich `POST /api/v1/vision/identify` (`backend/apps/vision/api.py` and `backend/apps/vision/services.py`) with additive `recommended_shape_hint`, `required_fields`, `validation_warnings`, and `duplicate_match` fields computed from `serial_rules.py` and `_item_shape_hint`, with pytest tests verifying Geiger Silver Bar missing-serial metadata and raw coin flip `recommended_shape_hint="coin"` pass.
- [x] 1.3 Add `POST /api/v1/vision/parse-code` in `backend/apps/vision/api.py` exposing the canonical backend slab barcode/QR parser across all grading services (NGC, PCGS, PSA, CGC, SGC, BGS, ANACS, ICG, PMG, PCGS Banknote, TAG), with pytest tests covering URL and linear barcode cases passing.
- [x] 1.4 Expose canonical acoustic ping profiles and physical authenticity tolerances from the backend reference API (and ensure the compiled offline corpus bundle includes them), with pytest tests asserting response parity with `backend/apps/catalog/reference_data/acoustic_ping_profiles.json`.

## 2. Web PWA Guided Capture Golden-Standard Uplift

- [x] 2.1 Port Mobile iOS's `guidedLock.ts` state machine (`0.28` center radius, `0.03` edge cutoff, `0.34..0.66` centered inset window, `4.0s` reverse flip arm window, front-to-back shape lock, and full lock completion on reverse) plus `cameraMetrics.ts` inset `coreEdge` blur check and `handInFrame` finger detection to `frontend/src/lib/`, with Vitest unit tests verifying corner subjects, carbon-fiber blur, fingers, and 4s flip window are gated identically to Mobile iOS.
- [x] 2.2 Update `frontend/src/components/GuidedCameraModal.tsx` and `frontend/src/pages/ScanAddPage.tsx` so Guided Scan opens by default in `Auto-Detect` + `Auto-Capture ON` with tracking corner brackets, captures full unclipped sensor `4:3` frames (removing `1:1`/`3:4`/`16:9` hard-crops in `drawNormalizedSource`), resets zoom to `1x` on back, and applies auto-zoom stepping where supported; verify with Vitest tests covering default startup, full-frame capture, and reverse reset.
- [x] 2.3 Add live slab barcode/QR scanning to `frontend/src/components/GuidedCameraModal.tsx` using native `BarcodeDetector` with a lazy-loaded Safari/WebKit JS decoder inside `vision.worker.ts`, resolving detected codes via `POST /api/v1/vision/parse-code` and pre-filling cert metadata; verify with Vitest tests covering both native `BarcodeDetector` and fallback paths.
- [x] 2.4 Add optional overhead camera level assist (`DeviceOrientationEvent` on mobile/tablet browsers, cleanly omitted on desktop) and a one-tap **Save & Scan Next** post-save flow returning directly to live Guided Scan Step 1; verify with Vitest tests covering desktop omission and Scan Next reset.

## 3. Web PWA Intake, Appraisal, Crop-Replace & Offline Outbox Parity

- [x] 3.1 Retire destructive browser-side `autoCrop.ts` and `harmonizeCropPair` intake staging crops in `frontend/src/pages/ScanAddPage.tsx` so staged previews show clean unclipped full frames and uploads ALWAYS send `cleanCutout: true`, `removeBackground: true`, `autoCrop: true`, and `shapeHint` (from `/vision/identify`'s `recommended_shape_hint`) for all categories (`coin`, `bar`, `slab`, `note`, `card`), disabling server auto-crop only on explicit manual edits; verify with updated `autoCropIntake.test.tsx` and `scanAddCoverage.test.tsx`.
- [x] 3.2 Standardize Web PWA single and batch save in `frontend/src/pages/ScanAddPage.tsx` onto `createItem(auto_appraise=false)` → sequential `uploadPhoto(OBVERSE then REVERSE, Idempotency-Key)` → `appraiseItem` (keeping `auto_appraise=true` only when no photos are attached), with Vitest tests asserting request order and deferred appraisal on upload error.
- [x] 3.3 Wire `frontend/src/lib/api.ts::uploadPhoto` with `replacePhotoId?: string` and add manual in-place photo re-cropping via `PhotoCropRotateView` in `frontend/src/pages/ItemDetailPage.tsx` (sending `replace_photo_id`, `auto_crop=false`, `clean_cutout=false`), with Vitest tests verifying photo ID and `is_primary` preservation without creating duplicates.
- [x] 3.4 Wire Web PWA `ScanAddPage.tsx` to `enqueueScanOutbox` (`frontend/src/lib/offlineCache.ts`) when offline or on pre-create network errors, and add automatic reconnect replay executing the 3-step idempotent intake sequence; verify with Vitest tests covering offline enqueue, partial upload replay, and duplicate prevention.

## 4. Mobile iOS & Android Native Alignment (API-First Consumers)

- [x] 4.1 Update `mobile/src/screens/scan/ScanReviewScreen.tsx` and `mobile/src/services/api.ts` to call `POST /api/v1/catalog/items/check-duplicate`, consume `recommended_shape_hint` / `required_fields` / `validation_warnings` / `duplicate_match` from `/api/v1/vision/identify`, and resolve live barcodes via `POST /api/v1/vision/parse-code` (keeping offline fallback when disconnected); verify with Jest tests in `scan.test.tsx` and `geigerSerialTracking.test.tsx`.
- [x] 4.2 Update `mobile/src/utils/physicalAuth.ts` to load acoustic ping profiles from the backend reference API / synced offline corpus instead of maintaining a divergent static JSON copy, and document the API-first contract checklist for the upcoming Android Native client; verify with Jest tests in `physicalAuthGuardrails.test.tsx`.

## 5. Cross-Platform Integration Verification

- [x] 5.1 Run full verification across backend (`uv run pytest` for catalog, vision, verification, and regression suites), Web PWA (`npx tsc --noEmit && npx vitest run`), and Mobile (`npx tsc --noEmit && npm test`), confirming zero regressions across all three clients.
