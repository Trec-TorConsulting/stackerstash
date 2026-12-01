# Design: Harden PWA Offline Tenant Isolation, Bundle Code-Splitting, and Frontend Dependencies

## Architectural Decisions

### 1. Deterministic Cache Purge on Logout & Auth Failure (`P5A-PWA-01`)
- Make `handleLogout()` in `frontend/src/App.tsx:91-97` `async`: clear `authToken`, `activeWorkspaceId`, `queryClient`, and **`await purgeClientVaultCaches()`** before transitioning to the logged-out UI state.
- In the startup `api.me()` effect (`App.tsx:47-57`), track `let active = true;` for unmount safety (`P5A-RTE-03`). In `.catch()`, clear `setAuthToken(null)`, `setActiveWorkspaceId(null)`, `queryClient.clear()`, and `await purgeClientVaultCaches()` before setting `checking = false`.

### 2. User + Workspace Namespacing & Strict `200`-Only Workbox Caching (`P5A-PWA-01`, `P5A-PWA-02`)
- **Workbox (`frontend/vite.config.ts:54-65`):**
  - Restrict `cacheableResponse.statuses` to `[200]` (removing `0`) so opaque responses are never cached.
  - Include both user identity (e.g., `X-User-Id` or a hash/token-derived user key stored in memory/session) and `X-Workspace-Id` in `cacheKeyWillBeUsed` so cached API/media responses are strictly isolated per `userId + workspaceId`.
- **IndexedDB (`frontend/src/lib/offlineCache.ts:13-96`):**
  - Namespace keys as `${userId}:${workspaceId}:${itemId}` (defaulting to purge if `userId` is absent).
  - Memoize the `IDBDatabase` connection promise with `onversionchange` -> `db.close()` rather than leaking a new handle per operation.
  - Enforce a 7-day `cachedAt` TTL on `getCachedItemSnapshot` reads and cap stored entries (e.g., 500 items with oldest-first eviction).

### 3. `usePwaInstall` & `React.lazy` Route Code Splitting (`P5A-PWA-03`, `P5A-RTE-01`)
- Initialize `installed` in `usePwaInstall.ts` using `window.matchMedia?.("(display-mode: standalone)").matches || Boolean((navigator as { standalone?: boolean }).standalone)`. Always `setDeferredPrompt(null)` in a `finally` block inside `promptInstall`.
- Convert authenticated and heavy routes in `frontend/src/App.tsx:17-28` (`AdminPortalPage`, `ScanAddPage`, `CollectionPage`, `ItemDetailPage`, `ContainersPage`, `SettingsPage`, `AuthPage`, `InviteAcceptPage`) to `React.lazy()` wrapped in `<Suspense>` with a lightweight loading fallback.

### 4. Resolving `cross-spawn` / `glob` / `minimatch` CVEs (`P10-SEC-01`)
- Update `frontend/package.json` / `package-lock.json` (via `npm audit fix` or `overrides`) to patched versions of `cross-spawn`, `glob`, and `minimatch`, and verify `npm audit --audit-level=moderate` passes cleanly.
