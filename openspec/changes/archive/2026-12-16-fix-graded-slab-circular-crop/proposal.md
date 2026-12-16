# Proposal

## Why

A real PCGS-graded 2009-S Guam quarter slab was identified correctly (SLAB / PCGS / PR 69 / cert) but vault photos were stored as 512×512 circular cutouts of the holder—no `SLAB_FRONT` / `SLAB_BACK`, label corners punched away, reverse bisecting the coin. Graded dual extract is falling back to raw circular-coin masking when rectangular holder isolation is not “clean and tall,” which violates the four-image slab pipeline users already expect.

## What Changes

- When dual extract runs for a graded coin slab, never store a circular porthole of the full holder as `OBVERSE` / `REVERSE`.
- Keep (or recover) a rectangular full-holder companion (`SLAB_FRONT` / `SLAB_BACK`) whenever a plausible holder silhouette exists, even if coin-in-holder detection fails.
- Emit a coin-only circular cutout only when the detected disk is the enclosed coin (rim inside the window), not a circle large enough to swallow the label and plastic body.
- If dual extract cannot isolate either layer cleanly, fall back to rectangular `shape_hint=slab` processing rather than coin circular masking.
- Add regression coverage for tall PCGS-like holders and awkward orientations (coin-upright / label inverted, landscape reverse) that previously produced round-masked slabs.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `catalog-inventory`: Strengthen the four-image graded coin slab pipeline so failed or partial dual extract cannot leave only a circular crop of the holder; rectangular holder cutouts remain the required companion (or sole) result when the item is a graded coin slab.

## Impact

- Server dual extract and cutout: `backend/apps/catalog/image_processing.py` (`extract_coin_and_slab_images`, holder isolation / `slab_ok` / `keep_slab`, circular fallback guards).
- Photo upload path: `backend/apps/catalog/api.py` (graded dual split fallback when coin-only circular result is unsafe for slabs).
- Tests: `backend/tests/test_image_processing*.py`, `backend/tests/test_catalog.py` dual-split cases.
- No API contract change; existing `OBVERSE` / `REVERSE` / `SLAB_FRONT` / `SLAB_BACK` labels stay.
- Out of scope: reprocessing / recropping the existing Guam vault photos in production, client live-reticle tuning, mint-mark field enrichment, DCAM grade string normalization, and changing which face is primary when both coin and slab layers exist.
