## Context
Pod 9 identified 11 High-severity and 8 Medium-severity defects in the mobile client caused by schema/contract drift (`search` vs `q`, `CURRENCY`/`BULLION`, `market_value` vs `market_value_unit`, `"NONE"` slab badges, `PortfolioScreen` & BYOK provider drift) and unsafe scan/storage shortcuts (`'mock_photo_uri.jpg'`, `normalizeImage` upscaling/fail-open, uncleaned temp files).

## Goals / Non-Goals
- **Goals:**
  - Align every mobile API request/response type and UI enum with the Django Ninja OpenAPI contract.
  - Eliminate `'mock_photo_uri.jpg'`, blind timer auto-snap claims, `normalizeImage` upscaling/EXIF fail-open, and `SILVER` hardcoding.
  - Clean up unencrypted temp photos/CSVs and isolate React Query caches per workspace/user.
- **Non-Goals:**
  - Adding net-new parity screens (Containers CRUD, editable ItemDetailScreen, Insurance Report, Sentry) — those are scoped in `mobile-full-web-parity`.

## Decisions
1. **API Contract & Enum Alignment:**
   - Replace `search` with `q` + 300ms debounce + `AbortSignal` + `useInfiniteQuery` + `isError` retry UI in `VaultHomeScreen`.
   - Use canonical `CATEGORIES` (`COIN`, `PAPER`, `BAR`, `ROUND`, `CARD`, `SLAB`, `FLIPPER`, `OTHER`) and all 13 `GRADING_SERVICES`; fix `shapeHint` (`'note'`, `'bar'`, `'rect'`, `'coin'`).
   - Send `market_value_unit` with `auto_appraise: false` in `IntakeReviewScreen`, calling `api.appraiseItem(itemId)` once after all photos upload; track `{ obverseUploaded, reverseUploaded, metadataDirty }` and `dirtyFields`, add Metal Type picker (`'NONE'` default), and call `navigation.popToTop()` after save.
   - Use `item.is_graded` / `grading_service !== 'NONE'` in `VaultHomeScreen` and hide `$0.00` Melt Value when `metal_type === 'NONE'`.
   - Align `PortfolioScreen` spot/P&L/allocation DTOs and `SettingsScreen` BYOK `gemini` casing + supported providers.
2. **Camera, `normalizeImage` & Security Hygiene:**
   - Delete `'mock_photo_uri.jpg'` fallback in `GuidedScanScreen`; require real `takePictureAsync` URI or surface error.
   - Fix `normalizeImage`: check source dimensions first, skip resize if `Math.max(w, h) <= 1600`, resize longest edge (`width: 1600` or `height: 1600`), and fail closed on error.
   - Add `tempFileRegistry` (`expo-file-system` `deleteAsync`) for camera/manipulator/picker/CSV files and sweep on `logout()`, plus `openSafeExternalUrl`, `https:`-only `resolveMediaUrl`, and workspace-keyed `['item', currentWorkspace?.id, id]`.

## Risks / Trade-offs
- Updating `api.ts` and `VaultHomeScreen` contracts requires updating the contract-bug-locking assertions in `api.test.ts`, `vault.test.tsx`, and `scan.test.tsx` (coordinated with `restore-100-percent-test-coverage-and-docs`).
