## 1. Backend: 2x2 Flip Coin-Window Crop & Staged Media Reuse

- [x] 1.1 Add `_crop_2x2_flip_coin_window_for_vision` in `backend/apps/vision/services.py` (used for Vision AI composites when a centered coin in a 2x2 flip occupies <55% of the frame, leaving full-frame OCR untouched) and unit-test it.
- [x] 1.2 Add workspace-scoped staged-media caching in `backend/apps/vision/services.py` / `api.py` returning `staged_media_ids` from `POST /api/v1/vision/identify`, and add `POST /api/v1/catalog/items/{item_id}/attach-staged-photos` in `backend/apps/catalog/api.py` with tests.

## 2. Visual Reference Library Seeding (2026 Coins)

- [x] 2.1 Add curated 2026 Semiquincentennial coin reference entries (2026 Emerging Liberty Dime, 2026 Semiquincentennial Half Dollar) to `data/corpus/visual/manifest.json` (using clean, licensed/public-domain reference images) and verify `build_visual_reference_index` populates `VisualReferenceEmbedding`.

## 3. Mobile iOS: Capture Consistency & Speculative Prep

- [x] 3.1 Update `mobile/src/screens/scan/CaptureScreen.tsx` to preserve obverse auto-zoom baseline into Step 2 (reverse) for consistent 2x2 flip framing and ensure `normalizedObverseRef` completes speculatively during Step 2.
- [x] 3.2 Update `mobile/src/screens/scan/ScanReviewScreen.tsx` and `mobile/src/api/` to consume `staged_media_ids` when available on **Add to Vault** (falling back cleanly to `api.uploadPhoto` if expired/offline).

## 4. Mobile iOS: Canonical `static_ref_key` & Mismatch Guard

- [x] 4.1 Create `mobile/src/scan/identityMismatch.ts` with `detectTitleDenominationMismatch` and `syncFieldsFromTitle`, and unit-test it.
- [x] 4.2 Wire the mismatch warning banner + one-tap fix button and `static_ref_key` propagation into `mobile/src/screens/scan/ScanReviewScreen.tsx`.

## 5. Verification, Release & Device Install

- [x] 5.1 Run backend pytest/ruff and mobile Jest/TypeScript checks for all modified files.
- [x] 5.2 Commit, PR, merge to `main`, build/push backend image, Helm deploy to `stackerstash`, seed `VisualReferenceEmbedding` in cluster, and install updated iOS app on connected iPhone (`make ios-install`).
