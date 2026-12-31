# Proposal: Cert Lookup & Vault Crop/Data Hygiene

## Why

1. On mobile `ScanReviewScreen`, when **Ask before BYOK** is enabled and the local offline corpus matches `queryText`, the client skips `api.identifyImages(...)` and misses the server's zero-token `CERT_LOOKUP` stage—leaving authoritative slab cert metadata unpopulated. Additionally, `CaptureScreen` waits until `ScanReviewScreen` uploads photos before starting cert lookup.
2. Auditing the production vault revealed items with uncropped `1536×2048` slab photos (on textured/glare-lit carbon-fiber desk mats with peripheral keyboard/mousepad clutter), 90°/180° rotated slab photos, and metal/fine-weight/denomination/cert-format errors (e.g. clad 1980-S Jefferson Nickel marked as `2.276 oz SILVER`, 2024 Kennedy 50c marked `0.999 oz SILVER`, 2005 ASE marked `0.00999 oz`, 1971-S Eisenhower Dollar marked `10 cents`, and `.69` grade suffixes stored inside PCGS `cert_number`).

## What Changes

- **Zero-Token Cert Lookup Priority on Mobile**: When on-device OCR/barcode or `prefilledCert` detects a `cert_number` + `grading_service` and the device is online, allow `CERT_LOOKUP` (0 AI tokens) to run even when **Ask before BYOK** is enabled (without escalating to paid Vision AI unless the user opts in), and pre-warm cert lookup when a slab cert is detected.
- **Textured Desk-Mat Slab Cropping & Upright Orientation**: Improve backend slab rail/holder detection (`_detect_slab_rails_bounds` / `extract_coin_and_slab_images` / `auto_orient_upright`) to isolate centered graded slabs on glare-lit carbon-fiber/textured mats and ensure 180° upside-down slabs (e.g., PCGS barcode/label at bottom) are oriented upright.
- **Vault Data & Photo Repair Command / Script**: Provide an idempotent Django management command (`repair_vault_hygiene`) that:
  - Re-crops and upright-orients uncropped (`>= 1400px` with background) or mis-oriented slab photos.
  - Strips `.grade` suffixes from PCGS `cert_number`, normalizes `221...` 10-digit certs, corrects metal/fine-weight/melt-value/denomination mismatches against canonical US/world coin rules & cert lookups, and logs a deterministic summary.

## Capabilities

### Added Capabilities
- `slab-cert-verification`: Zero-token `CERT_LOOKUP` priority when `Ask before BYOK` is active and a cert is detected on-device.
- `vision-identification`: Textured-mat slab isolation, 180° slab upright orientation, and idempotent vault photo/data hygiene repair.

## Impact

- `mobile/src/screens/scan/ScanReviewScreen.tsx`
- `backend/apps/catalog/image_processing.py`
- `backend/apps/catalog/management/commands/repair_vault_hygiene.py`
- `backend/tests/` and `mobile/src/__tests__/scan.test.tsx`
