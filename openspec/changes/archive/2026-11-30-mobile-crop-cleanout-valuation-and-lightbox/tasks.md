# Tasks

## 1. Backend Clean Cutout & Background Removal

- [x] 1.1 In `backend/apps/catalog/image_processing.py`, re-enable `remove_background` support in `process_item_image` so when `remove_background=True`, circular coins use `extract_coin_cutout` (clean circular alpha mask) and slabs/cards use `extract_rectangular_cutout` or GrabCut, outputting PNG with alpha channel (`force_png=True`), verifying via image processing tests.
- [x] 1.2 In `backend/apps/catalog/api.py`, update `upload_item_photo` to accept `remove_background: bool = Form(False)` and pass it to `process_item_image`, verifying photo upload tests.

## 2. Mobile In-App Valuation Appraisal Action

- [x] 2.1 In `mobile/src/services/api.ts`, add `appraiseItem` (`POST /valuation/items/{id}/appraise`) and `getAppraisalJob` (`GET /valuation/jobs/{job_id}`) methods.
- [x] 2.2 In `mobile/src/screens/vault/ItemDetailScreen.tsx`, implement an "Appraise Value" action with live polling of `/valuation/jobs/{job_id}`, showing an inline progress banner and updating market values upon completion.

## 3. Mobile Full-Screen Photo Lightbox with Pinch-to-Zoom

- [x] 3.1 In `mobile/src/screens/vault/ItemDetailScreen.tsx`, make hero and carousel images pressable to open a full-screen `Modal` with a `ScrollView` supporting pinch-to-zoom (`maximumZoomScale={4}`), pan, close button, and photo indicators.
- [x] 3.2 Add unit tests in `mobile/src/__tests__/vault.test.tsx` verifying photo tap opens lightbox modal and close button dismisses it.

## 4. Mobile Reticle Guidance & Clean Cutout Ingestion

- [x] 4.1 In `mobile/src/services/api.ts`, update `uploadPhoto` signature to accept `shapeHint?: string` and `removeBackground?: boolean = true`, appending both to the multipart upload payload.
- [x] 4.2 In `mobile/src/screens/scan/IntakeReviewScreen.tsx`, pass `shape_hint` (e.g. `coin` for coins/rounds, `rect` for slabs/cards, `note` for paper) and `remove_background=true` to `api.uploadPhoto`.
- [x] 4.3 Recompile the offline bundle to `mobile/ios/main.jsbundle` and run `cd mobile && npm test` to verify all tests pass without errors.
