# Tasks

## 1. Install `expo-image` & Shared `CachedMediaImage` Component

- [x] 1.1 Install SDK-compatible `expo-image` in `mobile/` via `npx expo install expo-image` and add Jest mock support in `mobile/jest.setup.js` (or `mobile/package.json` Jest config); verify `npx tsc --noEmit` and `npm test` pass.
- [x] 1.2 Create `mobile/src/components/CachedMediaImage.tsx` wrapping `expo-image` with `cachePolicy="memory-disk"`, `recyclingKey`, optional `placeholderUri` for progressive loading, clean error placeholder fallback, and throttled signed-URL expiry invalidation; add unit tests in `mobile/src/__tests__/cachedMediaImage.test.tsx` and verify Jest passes.

## 2. Migrate Mobile Screens to `CachedMediaImage`

- [x] 2.1 Update `mobile/src/screens/vault/VaultHomeScreen.tsx` to render item thumbnails using `CachedMediaImage` with `recyclingKey={item.id}` and signed-URL expiry recovery; verify `mobile/src/__tests__/vaultHomeScreen.test.tsx` and `mobile/src/__tests__/vault.test.tsx` pass.
- [x] 2.2 Update `mobile/src/screens/vault/ItemDetailScreen.tsx` (and `ZoomableImage.tsx` if applicable) to use `CachedMediaImage` with progressive `thumbnail_url` → full `url` loading and error fallback; verify `mobile/src/__tests__/itemDetailScreen.test.tsx` and `mobile/src/__tests__/photoComponents.test.tsx` pass.

## 3. Backend Legacy Thumbnail Backfill

- [x] 3.1 Add idempotent management command `backend/apps/catalog/management/commands/backfill_item_thumbnails.py` to generate missing WebP thumbnails for legacy `ItemPhoto` rows and add unit tests in `backend/tests/`; verify `pytest` passes for the new command tests.
