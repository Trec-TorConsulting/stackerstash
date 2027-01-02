# Design: Streamline Scan & ID Quality

## Context

Production scans of 2026 coins in 2x2 flips revealed five compounding issues across iOS capture, Vision AI preparation, visual indexing, and `ScanReviewScreen` → `createItem` hydration. This design addresses all five cohesively while preserving backward compatibility for web/PWA and offline scan queues.

## Goals / Non-Goals

- **Goals**:
  1. Keep obverse and reverse 2x2 flip captures at consistent coin-window scale on iOS (`CaptureScreen.tsx`) and crop 2x2 flip margins before Vision AI (`services.py`) without losing full-frame OCR of flip notes.
  2. Populate `VisualReferenceEmbedding` with 2026 Semiquincentennial coin references (starting with 2026 Emerging Liberty Dime & 2026 Semiquincentennial Half Dollar) so Stage 2B can assist/short-circuit locally.
  3. Reduce post-capture latency via speculative obverse normalization during Step 2 and optional staged-media reuse between `/vision/identify` and item photo attachment.
  4. Prevent split-brain between `Identify` and `Add to Vault` by adding a title vs. denomination/series mismatch guard on `ScanReviewScreen` and propagating `static_ref_key`.
- **Non-Goals**:
  - Replacing `qwen3-vl:8b` or changing the K3s Ollama cluster topology.
  - Breaking offline scan queueing (`enqueueScan`), which must continue to work with local file URIs when offline.

## Decisions

### 1. Consistent 2x2 Flip Framing (`CaptureScreen.tsx`) + Vision Coin-Window Crop (`services.py`)
- In `CaptureScreen.tsx`, Step 2 (`reverse`) currently resets or skips auto-zoom convergence when `autoZoom` hasn't settled on the smaller coin inside a 2x2 flip. We will preserve the obverse zoom target as the initial baseline on Step 2 when `shapeRef.current === 'coin'` so reverse captures start at the same focal scale.
- On the backend (`_prepare_images_for_vision` / `_build_vision_composite` in `backend/apps/vision/services.py`), add a lightweight center-circle/flip-window crop helper (`_crop_2x2_flip_coin_window_for_vision`) using `cv2`/Pillow: when an image has a bright/neutral square border surrounding a centered circular coin occupying `< 55%` of the frame width, crop tightly around the coin circle (+12% margin) for the Vision AI composite, while keeping the full uncropped image for `extract_text_from_images` (OCR) so handwritten flip notes are never lost.

### 2. Visual Reference Index (`visual-reference-library`)
- Check `data/corpus/visual/manifest.json` and `build_visual_reference_index` management command (`backend/apps/vision/management/commands/build_visual_reference_index.py`).
- Add curated public-domain / U.S. Mint reference image entries (or repo-local reference assets) for `2026 Emerging Liberty Dime` and `2026 Semiquincentennial Half Dollar` to `data/corpus/visual/manifest.json` and seed `VisualReferenceEmbedding` in the cluster during deployment.

### 3. Speculative Obverse Prep & Staged-Media Reuse
- In `CaptureScreen.tsx`, when Step 1 (`obverse`) finishes, trigger `normalizeImage(obverseUri)` asynchronously in the background (already partially present via `normalizedObverseRef`—ensure it runs immediately on Step 1 completion and passes `preNormalizedObverseUri` to `ScanReviewScreen`).
- In `backend/apps/vision/api.py` + `services.py`: when `POST /api/v1/vision/identify` runs, store the normalized JPEG bytes in Django's cache or a short-lived temp media key (`staged_media_ids: list[str]`, TTL 15 minutes, workspace-scoped) and return `staged_media_ids` in the identify response.
- Add `POST /api/v1/catalog/items/{item_id}/attach-staged-photos` (or extend `uploadPhoto` / `ScanReviewScreen` to call it when `staged_media_ids` are present, falling back to `api.uploadPhoto` if missing/expired or offline).

### 4. `ScanReviewScreen` Mismatch Guard & `static_ref_key` Propagation
- Add a pure helper `mobile/src/scan/identityMismatch.ts` (`detectTitleDenominationMismatch(title, denomination, series)` + `syncFieldsFromTitle(title, current)`) that detects contradictions such as `title` containing `Dime` while `denomination` is `ONE DOLLAR` / `Dollar` or `series` is `American Innovation Dollar`.
- Display an inline warning banner on `ScanReviewScreen` with a one-tap **"Fix to match title"** button (and auto-sync `denomination`/`series` when the user edits `title` to a clear coin denomination or accepts a catalog match).
- Preserve `static_ref_key` from `VisionIdentifyCandidate` in `ScanReviewScreen` state and include it in `buildCreatePayload()` so `POST /api/v1/catalog/items` persists the exact matched corpus key.

### 4. Photo Cropping & Variant Integrity (Lessons Learned)
- **Alias `remove_background` to `clean_cutout` in `process_item_image`**: Previously `process_item_image` executed `del remove_background`, silently skipping transparent circular/rectangular cutouts whenever a caller passed `remove_background=True` without `clean_cutout=True`. `clean_cutout = bool(clean_cutout or remove_background)` ensures both flags behave identically.
- **Never apply rounded-rectangle crops to near-square coins**: In `process_item_image` (`shape_hint="coin"`), `extract_rectangular_cutout` must only run if `_rect_aspect(card_rect) >= 1.35` so close-up coins whose rim touches the frame edge are never clipped into a rounded rectangle.
- **Always regenerate `thumbnail` and `variants` on re-crop**: Any re-crop, rotation, or background-removal pass on an existing `ItemPhoto` must update `thumbnail` and call `apply_variants(photo, processed_bytes)`; otherwise the web frontend continues serving stale `320`/`720`/`1080` WebP variants from the uncropped upload.
