# Tasks

## 1. Backend Precision Cutouts Engine
- [x] 1.1 In `backend/apps/catalog/image_processing.py`, enhance circular coin cutout formatting to center on a 1:1 square canvas with ~98% fill and anti-aliased transparency mask matching CoinSnap specs.
- [x] 1.2 In `backend/apps/catalog/image_processing.py`, implement 4-corner perspective deskewing for paper currency (`extract_deskewed_note_cutout`) using homography unwarping to eliminate camera tilt and keystoning.
- [x] 1.3 In `backend/apps/catalog/image_processing.py`, implement dual-layer slab extraction: clean rounded-corner outer slab cutout + automated inner-coin circular extraction.
- [x] 1.4 In `backend/apps/catalog/image_processing.py`, implement clean rounded-corner border clipping for bullion bars and trading cards.
- [x] 1.5 Add unit tests in `backend/tests/test_image_processing.py` covering coin centering, note deskewing, slab dual-extraction, and bar/card cutouts.

## 2. Mobile CSV Collection Importer
- [x] 2.1 In `mobile/src/services/api.ts`, add `importCsv` method to submit multipart CSV files to `/api/v1/catalog/import/csv`.
- [x] 2.2 Create `mobile/src/screens/vault/ImportCsvScreen.tsx` integrating `expo-document-picker` for selecting `.csv` files, showing column preview and upload progress.
- [x] 2.3 Add navigation entry and header action in `VaultHomeScreen.tsx` to launch the CSV Importer.

## 3. Mobile Vault & Collaboration Management
- [x] 3.1 In `mobile/src/services/api.ts`, ensure API methods exist for listing vaults (`getWorkspaces`), creating a vault, switching active vault, and managing collaborators/invites.
- [x] 3.2 Create `mobile/src/screens/vault/VaultManagementModal.tsx` allowing users to create vaults, switch vaults, invite members, and configure roles.
- [x] 3.3 Connect vault switching to `AuthContext` and query cache invalidation.

## 4. Mobile Advanced Faceted Search & Filters
- [x] 4.1 Create `mobile/src/screens/vault/FilterModal.tsx` with filter options for Category, Metal Type, Grading Service, Year Range, Containers, and Tags.
- [x] 4.2 Connect filter state to `VaultHomeScreen.tsx` item filtering and active filter badge indicators.

## 5. Mobile In-App Settings & BYOK Keys
- [x] 5.1 In `mobile/src/services/api.ts`, add methods to get and set workspace AI credentials (`getCredentials`, `setCredential`).
- [x] 5.2 Create `mobile/src/screens/settings/SettingsScreen.tsx` (or tab) allowing users to edit profile and input personal OpenAI/Anthropic/Gemini API keys.
- [x] 5.3 Add unit tests in `mobile/src/__tests__/` verifying CSV import, vault switching, filter modal, and settings.

## 6. Verification & Deployment
- [x] 6.1 Recompile iOS offline bundle `mobile/ios/main.jsbundle`.
- [x] 6.2 Run full mobile test suite (`npm test`) and backend test suite (`pytest`).
- [x] 6.3 Build multi-arch images, push to `registry.maddscientist.com`, and rollout to production k3s cluster.
