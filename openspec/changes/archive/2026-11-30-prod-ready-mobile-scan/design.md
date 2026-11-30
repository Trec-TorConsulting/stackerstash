# Design

## Context
The React Native mobile client in `mobile/` utilizes `expo-camera` for capture and calls backend REST endpoints (`/catalog/items`, `/catalog/items/{id}/photos`, `/vision/identify`). The current implementation contains minimal viewfinder controls, lacks image dimension normalization before upload, lacks grading/financial metadata fields, uses modal alerts for AI results, and is vulnerable to network dropouts during multi-step photo uploads. See `proposal.md` for motivation.

## Goals / Non-Goals

**Goals:**
- Provide enterprise-grade camera controls (1x/2x/3x zoom presets, torch, obverse thumbnail reference, photo library import).
- Optimize mobile network usage and memory by bounding captures to 1600px max dimension and 0.84 JPEG quality using `expo-image-manipulator`.
- Enable 90° rotation and preview adjustments in the staging review screen.
- Expand intake metadata to support professional numismatic requirements (graded slab service, grade, certificate number, purchase price, valuation).
- Replace blocking modal alerts with an interactive AI match candidate selector.
- Provide atomic, resilient photo upload with in-place retry to prevent orphan items and lost input on mobile connections.

**Non-Goals:**
- On-device CoreML / MLKit coin segmentation models (server-side vision AI remains the source of truth for identification and authoritative deskewing/cropping).
- Full barcode / QR code OCR scanning engine (manual cert entry supported in this change; barcode scanner can be layered subsequently).

## Decisions

### 1. Camera Zoom Mapping via `expo-camera`
- **Decision**: Implement discrete zoom preset pills (`1x`, `2x`, `3x`) on top of `CameraView`'s normalized `zoom` prop (0.0 to 1.0).
- **Rationale**: Macro close-ups of coin mint marks, dates, and slab certification labels require 2x–3x zoom on modern multi-lens iOS devices without physically bringing the phone too close and casting phone shadows over the item.
- **Alternatives Considered**: Continuous slider only (slider is difficult to operate with one hand while holding a coin; discrete quick-tap pills are faster and more reliable).

### 2. Client-Side Normalization with `expo-image-manipulator`
- **Decision**: Normalize raw captures immediately upon capture or picker selection using `manipulateAsync` to constrain `max(width, height) <= 1600` and encode at `compress: 0.84`.
- **Rationale**: Modern iPhones produce 48MP photos (~15MB each). Uploading two uncompressed full-res photos on mobile data takes 10+ seconds and risks memory crashes or gateway timeouts. 1600px is the optimal balance for backend vision AI inference while keeping file size under 400KB.
- **Alternatives Considered**: Raw upload with server-side resizing only (causes high client bandwidth usage and slow staging responsiveness).

### 3. Contextual Slab Disclosure & Numismatic Fields
- **Decision**: Keep the base review form minimal and clean. When the user captures in `slab` shape mode or toggles "Graded / Slabbed", conditionally disclose a dedicated card with:
  - Grading Service (PCGS, NGC, PMG, ANACS, CAC, PSA)
  - Grade (e.g. MS65, PR70, AU58)
  - Certification / Serial Number
  - Purchase Price & Current Valuation
- **Rationale**: Clean, uncluttered UI prevents overwhelming collectors cataloging raw coins while giving slab collectors exact enterprise-grade provenance fields.

### 4. Multi-Photo Library Import & Pair Matching
- **Decision**: Use `expo-image-picker` with `allowsMultipleSelection: true`. If 2 photos are chosen, assign photo 0 to Obverse and photo 1 to Reverse, and allow a 1-tap "Swap Front / Back" in review. If 1 photo is chosen, stage as Obverse with an option to pick the Reverse.
- **Rationale**: Collectors frequently photograph fronts and backs in their native iOS camera app and import them together in bulk.

### 5. Interactive AI Candidate Sheet vs Modal Alert
- **Decision**: Render identified AI candidates in an inline card or bottom-sheet list rather than triggering `Alert.alert`.
- **Rationale**: Enterprise apps do not interrupt user flows with multiple modal alerts. An inline candidate card displays confidence, series, and allows 1-tap autofill or rejection while keeping the photo preview in view.

### 5. Resilient Upload State Machine
- **Decision**: Structure `IntakeReviewScreen` submission into explicit phased states:
  `IDLE` -> `CREATING_ITEM` -> `UPLOADING_OBVERSE` -> `UPLOADING_REVERSE` -> `COMPLETE`.
  If an upload step fails, retain the created `itemId` and staged URIs in component state and surface an inline "Retry Photo Upload" banner.
- **Rationale**: On flaky cellular connections, creating the item succeeds but uploading high-res photos may drop. Without state tracking, users tap Save again and create duplicate items, or cancel and lose their metadata.

## Risks / Trade-offs

- **[Risk] `expo-image-manipulator` processing latency on older devices** → **Mitigation**: Process asynchronously with a smooth non-blocking indicator; max 1600px resize executes in under 120ms on modern iOS devices.
- **[Risk] User rotates photo multiple times, causing degradation** → **Mitigation**: Track the cumulative rotation angle (`0`, `90`, `180`, `270`) from the original staged URI rather than re-encoding lossy JPEGs repeatedly.
- **[Risk] Flaky network during intake save** → **Mitigation**: Persist the created `itemId` in the screen state so retry attempts only upload the missing photos without creating duplicate catalog records.
