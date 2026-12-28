# Proposal

## Why

Web PWA Scan currently delivers roughly 65–70% of the Mobile iOS golden standard, and eight core intake, capture, validation, and verification processes have drifted across backend, Web PWA, and Mobile iOS. Because the Web PWA serves every device without a native app (and users who prefer the browser over installing an app) while Android Native is being built alongside iOS Native, continuing to duplicate image cropping, duplicate checking, taxonomy/shape inference, barcode parsing, and appraisal sequencing per client causes inconsistent vault data and recurring bugs. Moving every shared process to an **API-First** backend contract and elevating Mobile iOS's zero-friction guided scan as the universal UX standard ensures identical outcomes across Web PWA, iOS Native, Android Native, and future clients.

## What Changes

- **Establish an API-First platform standard (`api-first-platform-standard`):**
  - Standardize **all** image processing (edge detection, transparent cutout, deskew, upright rotation, sibling size alignment, thumbnail/variant generation, in-place crop replacement) exclusively on the backend for every ingestion channel (PWA, iOS, Android, upload, bulk/API).
  - Enrich `/api/v1/vision/identify` with authoritative `recommended_shape_hint`, `required_fields` (e.g., `serial_number` for Geiger Silver Bars), `validation_warnings`, and `duplicate_match` so clients render API decisions instead of duplicating domain rules.
  - Add a centralized workspace-scoped duplicate-check endpoint (`POST /api/v1/catalog/items/check-duplicate`) normalizing `cert_number`, `serial_number`, and `assay_serial` with category rules (e.g., `CARD` title scoping).
  - Add a centralized slab barcode/QR parsing endpoint (`POST /api/v1/vision/parse-code`) backed by the same authoritative parser rules used during OCR/Vision identification.
  - Serve acoustic ping profiles and physical authenticity tolerances from the backend reference API (and offline corpus sync) so clients stop shipping static divergent JSON copies, with pass/fail verdicts computed solely by the backend evaluator.
  - Standardize `Idempotency-Key` retry semantics and shared intake state ordering across all clients.
- **Elevate Mobile iOS zero-friction guided capture as the cross-platform standard (`guided-camera-capture`):**
  - Default Web PWA (and upcoming Android Native) Guided Scan to **Auto-Detect + Auto-Capture ON**, non-destructive full-frame `4:3` sensor capture (removing `1:1`/`3:4`/`16:9` browser aspect hard-crops), a 4-second reverse flip arm window, front-to-back shape lock, and the full `guidedLock` state machine (`0.28` center radius, `0.03` cutoff, `0.34..0.66` centered inset, finger/hand rejection, inset `coreEdge` blur gate immune to textured mats, and full lock completion on reverse).
  - Retire destructive browser-side `autoCrop.ts` staging crops and `harmonizeCropPair` in favor of clean full-frame previews processed authoritatively by the backend pipeline.
  - Add auto-zoom stepping (where supported), live slab QR/barcode scanning (`BarcodeDetector` with lightweight Safari/WebKit fallback), optional overhead camera level bubble (`DeviceOrientationEvent` / accelerometer), and a one-tap **Save & Scan Next** loop.
- **Standardize intake ordering, in-place crop replacement, and offline outbox parity (`unified-intake-pipeline`):**
  - Enforce the universal three-step intake sequence for photo-bearing items on Web PWA, iOS, Android, and batch: `createItem(auto_appraise=false)` → sequential `uploadPhoto(clean_cutout=true, remove_background=true, shape_hint, Idempotency-Key)` (`OBVERSE` before `REVERSE`) → `appraiseItem`.
  - Support manual in-place photo re-cropping (`replace_photo_id`, `auto_crop=false`, `clean_cutout=false`) on Web `ItemDetailPage` as well as iOS/Android so cropping never creates duplicate photos.
  - Wire Web PWA `ScanAddPage` into the existing IndexedDB `scan-outbox` with automatic reconnect replay matching Mobile iOS/Android `offlineQueue`.

## Capabilities

### New Capabilities
- `api-first-platform-standard`: Backend-authoritative contracts for image ingestion/processing, `/vision/identify` normalization and validation metadata, centralized duplicate checks, slab barcode/QR parsing, verification profiles/verdicts, and thin-client cross-platform workflow consistency.

### Modified Capabilities
- `guided-camera-capture`: Elevates Mobile iOS zero-friction guided capture (Auto-Detect + Auto-Capture ON, full-frame capture, unified `guidedLock` gates, 4s reverse arm window, auto-zoom, live QR/barcode scanning, level assist, and Scan Next loop) across Web PWA, iOS, and Android, and replaces client-side `autoCrop.ts` preview cropping with backend-only processing.
- `unified-intake-pipeline`: Standardizes the `createItem(auto_appraise=false) → sequential uploadPhoto → appraiseItem` lifecycle, mandates universal in-place crop replacement (`replace_photo_id`), and brings Web PWA offline scan outbox replay to parity with Mobile iOS/Android.

## Impact

- **Backend (`backend/`):** `apps/catalog/api.py`, `apps/vision/api.py`, `apps/vision/services.py`, `apps/vision/ocr.py`, `apps/verification/` (additive endpoints and response fields; existing clients remain backward-compatible during rollout).
- **Web PWA (`frontend/`):** `GuidedCameraModal.tsx`, `ScanAddPage.tsx`, `ItemDetailPage.tsx`, `ScanPhotoSlots.tsx`, `ScanDetailsForm.tsx`, `lib/api.ts`, `lib/cameraMetrics.ts`, `lib/softAssistReadiness.ts`, `lib/offlineCache.ts`, new `lib/guidedLock.ts`, retirement/opt-out of `lib/autoCrop.ts`.
- **Mobile iOS & upcoming Android Native (`mobile/`):** `screens/scan/CaptureScreen.tsx`, `screens/scan/ScanReviewScreen.tsx`, `services/api.ts`, `services/offlineQueue.ts`, `utils/physicalAuth.ts` (switch local rule checks to API-first endpoints while keeping the proven golden-standard capture UX).
- **Out of Scope:** Native OS-only extras with no web equivalent (Apple Vision foreground subject lifting, CoreNFC slab tapping on iOS Safari, CoreHaptics, Spotlight/Widgets) and mutating existing production vault data.
