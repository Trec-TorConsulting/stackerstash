# Design

## Context

See [proposal.md](./proposal.md) for motivation. Current codebase audit identified **eight platform divergences** between Backend, Web PWA (`frontend/`), and Mobile iOS (`mobile/`), which must be consolidated before Android Native scales up:

1. **Image processing & cropping:** Mobile iOS sends `clean_cutout=true`, `remove_background=true`, and `shape_hint` for all categories; Web `ScanAddPage.tsx` omits them for `COIN`, `ROUND`, `BAR`, and `FLIPPER`, runs browser-side `autoCrop.ts` + `harmonizeCropPair`, and `GuidedCameraModal.tsx` hard-crops frames to `1:1`/`3:4`/`16:9` via `computeCoverCropRect`.
2. **Guided capture defaults & lock state machine:** Mobile iOS opens in Auto-Detect + Auto-Snap ON with `guidedLock.ts` (`0.28` center radius, `0.03` edge cutoff, `handInFrame`, inset `coreEdge` blur check, 4.0s reverse flip window, front→back shape lock, auto-zoom, and full completion on reverse). Web `GuidedCameraModal.tsx` receives `initialShape="coin"` (turning Auto-Capture OFF), uses a naive 3-tick counter, 1.4s flip cooldown, no hand gate, and `Math.max(meanEdge, innerEdge * 0.75)` blur gating.
3. **Intake & appraisal ordering:** Mobile iOS runs `createItem(auto_appraise=false) → sequential uploadPhoto → appraiseItem`. Web `ScanAddPage.tsx` sends `auto_appraise=true` during `createItem`, racing background appraisal before photos are uploaded.
4. **Duplicate detection:** Backend enforces normalized checks across `serial_number` and `assay_serial` (with `CARD` title scoping) on save; Web and Mobile each re-implement client-side `getItems({ q })` + `normalizeSerialForCompare` filtering independently.
5. **Category / shape / Geiger rules:** Duplicated across `backend/apps/catalog/serial_rules.py`, `backend/apps/catalog/api.py::_item_shape_hint`, `frontend/src/lib/geigerSerial.ts`, `frontend/src/pages/ScanAddPage.tsx::categoryFromTaxonomyOrTitle`, `mobile/src/utils/barSerial.ts`, and `mobile/src/screens/scan/ScanReviewScreen.tsx::categoryFromTaxonomyOrTitle`.
6. **Slab barcode/QR parsing:** Duplicated between `frontend/src/lib/certPatterns.ts` and `mobile/src/lib/certPatterns.ts`, and live scanning is wired only in iOS (`useObjectOutput`) and Web POS (`CameraScanButton.tsx`), not Web `GuidedCameraModal`.
7. **In-place manual crop replacement:** Backend `POST /api/v1/catalog/items/{id}/photos` supports `replace_photo_id` and Mobile iOS `ItemDetailScreen` uses it; Web `frontend/src/lib/api.ts` and `ItemDetailPage.tsx` do not yet expose in-place photo re-cropping.
8. **Offline scan outbox & verification profiles:** Mobile iOS replays queued scans via `offlineQueue.ts`; Web `offlineCache.ts` defines `scan-outbox` helpers, but `ScanAddPage.tsx` only persists drafts without enqueue/replay. Mobile also ships a static `mobile/src/data/acousticPingProfiles.json` separate from `backend/apps/catalog/reference_data/acoustic_ping_profiles.json`.

## Goals / Non-Goals

**Goals:**
- Make the backend API the single source of truth for media processing, identification normalization, validation rules, duplicate detection, barcode/QR parsing, and verification tolerances/verdicts.
- Give Web PWA, iOS Native, and Android Native identical zero-friction Guided Scan UX (full-frame capture, Auto-Detect + Auto-Snap ON, unified `guidedLock` math, live QR/barcode scanning, level assist where sensors exist, and Scan Next loop).
- Keep all new backend endpoints and response fields additive for smooth zero-downtime rollout.

**Non-Goals:**
- Replacing native OS-only capabilities that have no browser equivalent (Apple Vision foreground lifting, CoreNFC on iOS Safari, CoreHaptics, Widgets/Spotlight).
- Introducing a monolithic cross-platform UI framework (Web stays React/Vite; iOS/Android stay React Native / native).
- Changing existing production database records.

## Decisions

### D1: Backend-only image processing pipeline (retire browser `autoCrop.ts` staging crop)
- **Decision:** Every client uploads upright, EXIF-stripped full-frame images (`<= 2048px`) with `auto_crop=true`, `clean_cutout=true`, `remove_background=true`, and `shape_hint` (`coin`, `slab`, `bar`, `note`, `rect`). Retire browser-side `autoCrop.ts` + `harmonizeCropPair` during staging and stop aspect-cropping frames in `GuidedCameraModal.tsx::drawNormalizedSource` (always capture full sensor `4:3` frame, honoring zoom only when applied).
- **Rationale:** Guarantees identical vault images across PWA, iOS, Android, and uploads, eliminates preview-vs-saved mismatches, and ensures the backend's hardened `0.20.41` dark-backdrop/slab-rail/upright-OCR pipeline always receives full unclipped borders.
- **Alternative considered:** Keeping client preview-crop in `autoCrop.ts`. Rejected because it frequently disagrees with backend cutouts and adds maintenance overhead plus OOM risk on mobile browsers.

### D2: Uniform 3-step intake sequence across all platforms
- **Decision:** Standardize `POST /items(auto_appraise=false)` → sequential `POST /items/{id}/photos` (`OBVERSE` then `REVERSE` with `Idempotency-Key`) → `POST /items/{id}/appraise` for all photo-bearing items (single, batch, and offline replay). Keep `auto_appraise=true` only for photo-less manual/CSV creates.
- **Rationale:** Prevents background appraisal jobs from starting before photos exist on disk and eliminates Web vs Mobile race conditions.

### D3: Additive API-first contracts for Vision, duplicates, and barcode parsing
- **Decision:**
  1. Add `POST /api/v1/catalog/items/check-duplicate` returning `{ duplicate: boolean, match: { id, title, matched_field, matched_value } | null }` using `serial_rules.normalize_serial_for_compare` and existing `CARD` title-scoping rules.
  2. Enrich `POST /api/v1/vision/identify` response with additive top-level/candidate fields: `recommended_shape_hint`, `required_fields: string[]`, `validation_warnings: string[]`, and `duplicate_match`. Keep server `POST /items` enforcement as the final safety net.
  3. Add `POST /api/v1/vision/parse-code` wrapping the canonical backend cert/barcode parser across all supported grading services.
- **Rationale:** Eliminates 3 copies of business logic across Python and TypeScript without breaking older clients.

### D4: Port golden-standard `guidedLock` and `coreEdge` gates to Web PWA (and Android spec)
- **Decision:** Port Mobile iOS's `guidedLock.ts`, `cameraMetrics.ts` inset `coreEdge` blur check, `isFingerReach`, `captureZoom.ts` auto-zoom stepping, 4.0s reverse flip arm window, front→back shape lock, and full completion on reverse directly into `frontend/src/lib/` and `GuidedCameraModal.tsx`. Keep `GuidedCameraModal` starting in `reticleMode='auto'` + `autoCapture=true` regardless of the default `form.category` on `ScanAddPage`.
- **Rationale:** Matches Mobile iOS's proven capture reliability and prevents carbon-fiber glare/corner false-snaps on Web and Android.
- **Alternative considered:** Sharing a monorepo workspace package now. Deferred as a follow-up refactor once Android Native structure is finalized; documenting identical pure-TS contracts and golden test fixtures guarantees lockstep parity first.

### D5: Cross-browser live slab barcode/QR detection
- **Decision:** In `GuidedCameraModal.tsx`, scan downsampled live frames via native `BarcodeDetector` (Chrome, Edge, Android) when present; on Safari/WebKit where `BarcodeDetector` is absent, lazily import a lightweight decoder (`zxing` or `jsqr` in the existing vision Web Worker) throttled at ~2 Hz so capture stays smooth. Resolve scanned raw values via `POST /api/v1/vision/parse-code`.
- **Rationale:** Works across every device Tobey listed (desktop, Android, iPhone Safari PWA) with zero main-thread jank and zero Safari bundle bloat when unused.

### D6: In-place manual crop replacement on Web `ItemDetailPage`
- **Decision:** Extend `frontend/src/lib/api.ts::uploadPhoto` with `replacePhotoId?: string` (matching `mobile/src/services/api.ts`) and add a Crop action wired to `PhotoCropRotateView` inside `ItemDetailPage.tsx` passing `replacePhotoId`, `autoCrop: false`, `cleanCutout: false`.
- **Rationale:** Reuses the `0.20.41` backend `replace_photo_id` contract already live in production so Web and iOS behave identically.

### D7: Backend-served verification profiles & Web PWA `scan-outbox` replay
- **Decision:**
  - Expose canonical acoustic ping profiles and physical authenticity tolerance tables through the backend reference/corpus sync endpoint so iOS, Android, and Web consume a single source of truth; remove drift from `mobile/src/data/acousticPingProfiles.json`.
  - Wire `ScanAddPage.tsx` to `enqueueScanOutbox` when offline (or on network failure before item creation) and add a reconnect replay hook executing D2 (`createItem → uploadPhoto with Idempotency-Key → appraiseItem`).

## Risks / Trade-offs

- **iOS Safari PWA `getUserMedia` / torch / zoom limits** → Detect capabilities dynamically (`track.getCapabilities()`), degrade zoom to digital preview scale only if hardware zoom unavailable, omit torch button cleanly if unsupported, and keep native `<input type="file" capture="environment">` fallback prominent.
- **Lazy JS barcode decoder bundle size on Safari** → Code-split and load inside `vision.worker.ts` only when `GuidedCameraModal` opens on a browser without `BarcodeDetector`.
- **Slightly longer upload payloads without browser pre-crop** → Already capped at `2048px` + `0.83–0.92` quality with `Idempotency-Key` retries, matching Mobile iOS today.
- **Additive API rollout compatibility** → Older mobile builds continue to work unchanged until updated; new endpoints (`check-duplicate`, `parse-code`) and response fields (`recommended_shape_hint`, `required_fields`, `duplicate_match`) are purely additive.

## Migration Plan

1. Deploy backend additive API-first contracts first (`check-duplicate`, `parse-code`, enriched `/vision/identify`, verification profile endpoint).
2. Roll out Web PWA changes (`GuidedCameraModal` golden-standard uplift, `ScanAddPage` backend-only cutout + 3-step intake + offline outbox + Scan Next, `ItemDetailPage` in-place crop replacement).
3. Update Mobile iOS to consume the new API-first endpoints while retaining its existing golden-standard capture UX; use the same contracts as the baseline blueprint for Android Native.
4. Rollback is straightforward at every step because no destructive DB migrations are required and existing API fields stay intact.
