# Design

## Context

See `proposal.md` for motivation. Today:
- The backend (`backend/apps/catalog/image_processing.py`) generates a `720px` max-edge WebP thumbnail (`quality=85`) for new uploads, imports, and rotations, and serves media via HMAC-signed URLs (`build_signed_media_url`) with a short expiry window.
- `mobile/package.json` uses Expo SDK 58 (`"expo": "~58.1.1"`) and does not include `expo-image`.
- `VaultHomeScreen.tsx` and `ItemDetailScreen.tsx` use React Native's built-in `<Image>` with no `onError` handler, no disk cache beyond `NSURLCache`, and no downsampling.
- TanStack Query persists item lists to `AsyncStorage` (`@tanstack/query-async-storage-persister`), so reopening the app after signed URLs expire can render stale URLs that return HTTP `403`.

## Goals / Non-Goals

**Goals:**
- Eliminate intermittent blank images on iOS across `VaultHomeScreen` and `ItemDetailScreen`.
- Reduce memory pressure in `FlatList`s by downsampling thumbnails to their rendered dimensions and caching decoded/compressed assets on disk via `expo-image`.
- Recover automatically from expired signed URLs in persisted query caches.

**Non-Goals:**
- Changing the backend's domain-separated HMAC media signing TTL or weakening workspace-bound media URL security.
- Replacing local `file://` camera preview `<Image>` usage where `expo-image` is unnecessary (though `CachedMediaImage` can safely accept `file://` URIs too).

## Decisions

### 1. Adopt `expo-image` via a shared `CachedMediaImage` wrapper
- Install `expo-image` using `npx expo install expo-image` so the version matches Expo SDK 58.
- Create `mobile/src/components/CachedMediaImage.tsx` wrapping `Image` from `expo-image` with:
  - `cachePolicy="memory-disk"`
  - `transition={150}`
  - `recyclingKey={uri}` for `FlatList` cell recycling stability
  - `placeholder={thumbnailUri ? { uri: thumbnailUri } : undefined}` for progressive loading on detail views
  - `onError` handler that swaps to a clean icon placeholder and optionally invokes a debounced `onSignedUrlError` callback.
- **Alternative considered**: Keeping React Native `<Image>` and adding manual `onError` + retry state. Rejected because bare `<Image>` on iOS still lacks reliable disk caching, `FlatList` recycling keys, and native downsampling.

### 2. Bounded signed-URL expiry recovery
- When `CachedMediaImage` fails to load a signed `/media/s/` URL, invoke a module-level throttled callback (at most once per 30 seconds per query key) that calls `queryClient.invalidateQueries` for `['items']` / `['item', id]` so fresh signed URLs are fetched without causing retry loops when offline.

### 3. Legacy thumbnail backfill
- Add an idempotent Django management command `backfill_item_thumbnails` in `backend/apps/catalog/management/commands/` that scans `ItemPhoto` rows where `thumbnail` is empty and generates `720px` WebP thumbnails using `generate_image_thumbnail`, preventing legacy items from serving multi-megabyte originals in mobile lists.

## Risks / Trade-offs

- [Native module addition] → `expo-image` includes native iOS/Android code, so a fresh development/EAS build (`npx expo run:ios` or EAS build) is required after installation.
- [Offline image errors triggering invalidation] → Gate signed-URL invalidation on `NetInfo` online state and a 30s cooldown so offline browsing never loops.
