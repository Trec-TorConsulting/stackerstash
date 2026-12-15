# Proposal

## Why

After the circular-porthole fix, a re-scan of the same PCGS Guam quarter still failed: `SLAB_FRONT`/`SLAB_BACK` were the full phone frame on a carbon-fiber mat (no tight holder trim), and `OBVERSE`/`REVERSE` remained useless circular masks of desk/plastic. Graded-slab vault photos must be a clear rectangular holder cutout, not a full-frame dump or a bad coin circle.

## What Changes

- Isolate a small graded coin holder on a large dark/textured mat into a tight rectangular cutout (transparent outside), not the whole camera frame.
- Reject “recovered” slab companions that are effectively full-frame opaque phone portraits.
- Drop garbage coin-face circles when the enclosed window cannot be isolated cleanly (prefer holder-only rather than a wrong circle).
- Add regression coverage for a small PCGS-like slab on a carbon-fiber mat matching the failed Guam re-scan.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `catalog-inventory`: Graded coin slab clean cutout / dual-split must produce a tight rectangular holder companion on dark mats, refuse full-frame faux slabs, and omit bad coin circles when the window is not found.

## Impact

- `backend/apps/catalog/image_processing.py` (holder isolation on textured dark mats, usable-slab / full-frame guards).
- `backend/apps/catalog/api.py` (graded dual-split recovery acceptance criteria; drop unsafe coin-only).
- Tests in `backend/tests/test_image_processing.py` and `backend/tests/test_catalog.py`.
- Out of scope: recropping existing vault items, client live-reticle changes, cert/grade field cleanup.
