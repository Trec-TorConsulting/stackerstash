# Proposal

## Why

Captured collectibles are often photographed rotated or upside-down (observed: 2019 Lincoln cent reverse stored with the shield/`ONE CENT` rolled ~90°). EXIF normalization alone does not fix **content** orientation. Today `auto_orient_upright` runs only for some rectangular/`note` clean-cutout paths—not for **coins**—so vault galleries and AI ID see sideways faces. Users expect Obverse and Reverse to land **reading-upright** after capture/crop regardless of how the phone was held.

## What Changes

- After subject cutout/crop (and for standard auto-crop uploads), the server SHALL rotate each photo to a **content-upright** orientation for coins, cards, slabs/notes, and both Obverse and Reverse faces.
- Extend upright orientation beyond EXIF and beyond the current note/rect-only path so `shape_hint=coin` is included.
- Keep manual 90° rotate as a user override after auto-upright.
- Prefer deterministic geometry/OCR/typography cues; escalate lightly only if needed—no requirement to call full Vision ID solely for rotation.

## Capabilities

### New Capabilities

- (none)

### Modified Capabilities

- `catalog-inventory`: Require content-upright orientation as part of server photo processing / clean cutout for coin and rectangular subjects (Obverse and Reverse).
- `image-authenticity-and-quality-gate`: Require upright content orientation in the automatic processing pipeline alongside deskew/crop/enhance.

## Impact

- Backend: `backend/apps/catalog/image_processing.py` (`auto_orient_upright` / coin-aware orientation, `process_item_image` for all relevant `shape_hint`s), tests in `test_image_processing.py`.
- Downstream: better vault presentation and more reliable OCR/Vision ID (denomination text readable).
- Deploy: HomeLab K3s backend; existing sideways photos need re-upload/recrop or a later reprocess command (optional follow-up, not required in v1).
- Related: pairs well with `fix-ocr-text-overconfident-misid` (readable `ONE CENT`) and card cutout hardening.
