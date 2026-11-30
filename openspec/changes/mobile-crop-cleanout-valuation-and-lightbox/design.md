# Design

## Context

The backend image processing pipeline (`backend/apps/catalog/image_processing.py`) already possesses circular mask extraction (`extract_coin_cutout`), card/slab detection (`detect_card_rectangle`), and GrabCut background removal (`_remove_background_grabcut`). However, background removal was previously disabled in `process_item_image` and defaulted to `False` in `upload_item_photo`, resulting in rectangular crops that retain desk/table backgrounds around circular coins. Meanwhile, the React Native mobile client (`mobile/src/screens/vault/ItemDetailScreen.tsx`) displays photos in non-interactive views and lacks an action to trigger or poll valuation jobs.

## Goals / Non-Goals

**Goals:**
- Provide a native full-screen modal with pinch-to-zoom (up to 4x) and pan on `ItemDetailScreen.tsx` for all item photos.
- Implement in-app valuation appraisal trigger and status polling on `ItemDetailScreen.tsx` via `api.appraiseItem` and `api.getAppraisalJob`.
- Re-enable `remove_background` in `process_item_image` and `upload_item_photo` so that coins are isolated with clean, circular anti-aliased alpha masks (`extract_coin_cutout`) and slabs/cards with tight rectangular cutouts.
- Pass `shape_hint` and `remove_background=true` from the mobile client during intake photo upload.

**Non-Goals:**
- Replacing Expo Camera with custom native Objective-C/Swift camera drivers.
- Changing historical valuation calculation math or spot price feeds.
- Forcing background removal on existing historical photos retroactively (applied to new uploads or manual recrop requests).

## Decisions

### 1. iOS Lightbox via Native Modal and Zoomable ScrollView
- **Decision**: Implement the photo lightbox on iOS using React Native's built-in `Modal` containing a `ScrollView` with `maximumZoomScale={4}`, `minimumZoomScale={1}`, and `centerContent={true}`.
- **Rationale**: React Native's native iOS `UIScrollView` backing provides hardware-accelerated, fluid pinch-to-zoom and pan gestures with zero added dependencies, maintaining full offline stability and avoiding complex gesture handler conflicts.
- **Alternatives Considered**: Adding third-party libraries (e.g. `react-native-image-viewing`), which introduce native linking risks and pod dependencies.

### 2. Guarded Server Background Removal
- **Decision**: Keep `remove_background=False` as the default in `upload_item_photo` to preserve backward compatibility, but fully execute `remove_background` when set to `True`:
  - For `shape_hint == "coin"`: Detect circular contour via `detect_circular_coin` and extract an anti-aliased circular alpha mask via `extract_coin_cutout`.
  - For `shape_hint in ("rect", "note", "bar")` or slabs: Extract rectangular cutout via `extract_rectangular_cutout` or guarded GrabCut.
  - Return PNG format (`force_png=True`) to preserve the alpha channel.
- **Rationale**: This gives mobile and PWA clients full control to request pure CoinSnap-style cutouts while protecting non-standard documents or receipts from unwanted masking.

### 3. Mobile Upload Parameters & Reticle Pre-Framing
- **Decision**: Update `mobile/src/services/api.ts`'s `uploadPhoto` to accept `shapeHint?: string` and `removeBackground?: boolean` (defaulting to `true` on mobile intake). `IntakeReviewScreen.tsx` computes the appropriate shape hint from the item category (`coin` for raw coins/rounds, `rect` for slabs/cards, `note` for paper currency).
- **Rationale**: By providing the category shape hint up front, OpenCV avoids ambiguous multi-object guesses and directly applies the correct segmentation geometry.

### 4. Asynchronous Appraisal Polling on Mobile
- **Decision**: Mirror the PWA valuation polling pattern in `ItemDetailScreen.tsx`: tapping "Appraise Value" posts to `/valuation/items/{id}/appraise` to obtain an `AppraisalJob`, then polls `/valuation/jobs/{job_id}` at 1.5-second intervals until reaching `COMPLETED` or `FAILED`, updating the item's market value upon completion.
- **Rationale**: Keeps the UI responsive during multi-source comps evaluation and AI search grounding without blocking the user interface.

## Risks / Trade-offs

- **[Risk]** Heavy glare or complex wood grain could cause circular coin edge detection to misjudge coin radius.
  - **Mitigation**: If `detect_circular_coin` confidence is low or circle detection fails, fallback to guarded GrabCut or axis-aligned crop box rather than corrupting the image.
- **[Risk]** Large 4x zoom inside `ScrollView` on low-memory devices.
  - **Mitigation**: `maximumZoomScale` is capped at 4x and images are downscaled to 1600px during intake normalization.
