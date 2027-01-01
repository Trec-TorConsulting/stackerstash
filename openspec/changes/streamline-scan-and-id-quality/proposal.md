# Proposal

## Why

Today's iOS scan-to-vault pipeline has four friction and reliability gaps observed in production scans of 2026 coins in 2x2 flips:
1. Uncropped 2x2 flip reverses shrink the coin to ~1/3 of the Vision AI composite, causing denomination misreads (`ONE DIME` vs. `ONE DOLLAR`).
2. `VisualReferenceEmbedding` (Stage 2B) is empty in production, leaving new 2026 releases (e.g., Emerging Liberty Dime, Semiquincentennial Half Dollar) entirely dependent on pre-2026 VLM weights.
3. Identification only begins after both captures finish and photos are uploaded twice (once for `/vision/identify`, once for `/catalog/items/{id}/photos`).
4. `ScanReviewScreen` allows editing `title` without syncing or flagging mismatches against `denomination`, `series`, and `year`, so **Add to Vault** can hydrate the wrong `static_ref_key` (e.g., `us_innovation_dollar_2025` for a dime).

## What Changes

1. **Consistent Coin-Window Cropping for Vision AI**: When a 2x2 flip or wide-border capture is sent to Vision AI, extract/send a tight coin-window crop alongside OCR of any outer flip text so rim legends retain full pixel density.
2. **Visual Reference Index Seeding (2026 Releases & Core Types)**: Seed and activate `VisualReferenceEmbedding` in the cluster/build pipeline (including public-domain / U.S. Mint 2026 Semiquincentennial coin references) so Stage 2B provides fast local hints/short-circuits.
3. **Speculative Front-Side Pre-Processing & Single-Upload Staged Media**: Normalize and pre-stage the obverse photo during the reverse flip (and optionally attach staged identify media on `createItem` or reuse staged tokens) to cut post-capture latency and avoid duplicate photo uploads.
4. **Canonical Sync & Mismatch Guard on `ScanReviewScreen` + Corpus-Grounded ID**: Detect and warn (or auto-sync via catalog search/picker) when `title` conflicts with `denomination` / `series` / `year` before **Add to Vault**, and enable/propagate `static_ref_key` / `selected_issue_id` from `identify` through `createItem`.
5. **Consistent 2x2 Flip Framing & Auto-Zoom on `CaptureScreen`**: Ensure Step 2 (reverse) applies the same tight coin-circle framing inside 2x2 flips as Step 1 (obverse) so both captures match in scale.

## Capabilities

### Modified Capabilities
- `guided-camera-capture`: Require consistent coin-window framing/cropping across obverse and reverse 2x2 flip captures and speculative front-side normalization during the reverse flip.
- `vision-identification`: Add coin-window crop prioritization for 2x2 flip Vision AI inputs and staged-media reuse between `identify` and item photo attachment.
- `visual-reference-library`: Include 2026 Semiquincentennial coin reference entries and ensure index seeding is runnable/active in deployment.
- `item-reference-hydration`: Enforce `ScanReviewScreen` title/denomination/series mismatch detection and canonical `static_ref_key` propagation from `identify` to `createItem`.

## Impact

- **Mobile (`mobile/src/screens/scan/CaptureScreen.tsx`, `ScanReviewScreen.tsx`, `mobile/src/lib/`, `mobile/src/api/`)**: Consistent reverse framing, speculative obverse prep, staged-media attachment or single-upload path, and `ScanReviewScreen` mismatch guard + catalog picker sync.
- **Backend (`backend/apps/vision/`, `backend/apps/catalog/`)**: Coin-window crop helper for 2x2 flip Vision inputs, staged media attachment endpoint/support, visual reference manifest/seeding for 2026 coins, and `CORPUS_GROUNDED_IDENTIFY_ENABLED` / `static_ref_key` propagation.
- **Deployment**: Backend Docker image + Helm deploy to `stackerstash` namespace; iOS device build/install via `make ios-install` to connected iPhone (`00008160-00141CA01480000A`).
