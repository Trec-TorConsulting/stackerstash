# Proposal

## Why

Images on the iOS mobile app intermittently fail to render (showing blank slots or missing thumbnails) in vault lists and item detail views. Although the backend generates 720px WebP thumbnails, the native client renders them with React Native's bare `<Image>` component—which lacks disk caching, downsampling, retry, and error fallbacks—and can attempt to load expired HMAC-signed media URLs restored from the persisted TanStack Query cache.

## What Changes

- Replace bare React Native `<Image>` rendering for remote item media on native mobile (`VaultHomeScreen`, `ItemDetailScreen`, `ZoomableImage`) with a shared `CachedMediaImage` component built on `expo-image` (`memory-disk` caching, native downsampling, `onError` fallback placeholder, and smooth fade-in transitions).
- Add expired signed-URL resilience on mobile: detect `403`/load failures on signed `/media/s/` URLs and trigger a bounded React Query refetch (or fall back cleanly to the placeholder) so persisted cache entries with expired signatures recover automatically on app resume.
- Optimize thumbnail sizing for mobile list views by supporting a compact list thumbnail size (e.g., `256px`–`360px` WebP) or native `expo-image` downsampling, and use progressive thumbnail-to-full-resolution loading in `ItemDetailScreen` so the carousel displays immediately without decoding full-size images up front.
- Add a backend management command or lazy backfill for legacy `ItemPhoto` records missing a generated `thumbnail` so older items do not fall back to full-resolution images in lists.

## Capabilities

### New Capabilities

<!-- No new standalone capabilities; extends native mobile client image rendering and reliability. -->

### Modified Capabilities

- `native-mobile-client`: Add a requirement for resilient, disk-cached, downsampled remote image rendering with signed-URL expiry recovery and progressive detail loading on iOS and Android.

## Impact

- **Mobile (`mobile/package.json`, `mobile/src/components/CachedMediaImage.tsx`)**: Install SDK-compatible `expo-image` via `npx expo install expo-image`, implement `CachedMediaImage` with `cachePolicy="memory-disk"`, error fallback, and signed-URL refresh hook.
- **Mobile Screens (`VaultHomeScreen.tsx`, `ItemDetailScreen.tsx`, `ZoomableImage.tsx`)**: Migrate remote photo rendering to `CachedMediaImage` with thumbnail-first progressive loading in `ItemDetailScreen`.
- **Backend (`backend/apps/catalog/`)**: Optional management command to backfill missing `ItemPhoto.thumbnail` derivatives for legacy items.
- **Tests (`mobile/src/__tests__/`)**: Unit tests for `CachedMediaImage` error fallback, signed-URL expiry recovery, and updated screen tests.
