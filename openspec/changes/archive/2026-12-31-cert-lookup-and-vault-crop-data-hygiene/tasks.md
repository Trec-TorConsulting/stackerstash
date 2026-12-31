# Tasks: Cert Lookup & Vault Crop/Data Hygiene

- [x] 1.1 Update `mobile/src/screens/scan/ScanReviewScreen.tsx` so `Ask before BYOK` does not bypass `api.identifyImages` (`CERT_LOOKUP`) when `effectiveBarcodeHint` is present, and add a unit test in `mobile/src/__tests__/scan.test.tsx`.
- [x] 2.1 Diagnose and fix `_detect_slab_rails_bounds` / `extract_coin_and_slab_images` in `backend/apps/catalog/image_processing.py` for slabs on reflective/textured desk mats (including `94afa874` and `c8ca6596`), and add backend unit tests.
- [x] 3.1 Create `backend/apps/catalog/management/commands/repair_vault_hygiene.py` (`--workspace`, `--apply`) for idempotent slab photo re-crop/upright-orient and metadata/weight/cert normalization, with unit tests.
- [x] 4.1 Run mobile and backend tests, validate & archive OpenSpec change, commit/push/merge to `main`, deploy backend, and run `repair_vault_hygiene --apply` on the production workspace.
