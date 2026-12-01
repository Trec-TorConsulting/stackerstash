# Change: Harden PWA Offline Tenant Isolation, Bundle Code-Splitting, and Frontend Dependencies

## Why
Audit Pod 5A (`pod5a_frontend_infra_seo_pwa.md`) and Audit Pod 10 (`P10-SEC-01`) identified High-severity multi-tenant offline cache leaks, bundle bloat, and dependency CVEs in `frontend/`:
1. **Stale Vault Data Retained on Auth Failure & Unawaited Logout (`P5A-PWA-01`, `App.tsx:47-69, 91-97`):** When `api.me()` fails on startup (expired/401 token), `App.tsx` clears the token but never clears `activeWorkspaceId` or `purgeClientVaultCaches()`. In `handleLogout()`, `void purgeClientVaultCaches()` is not awaited, risking incomplete IndexedDB/Workbox deletion before another user signs in.
2. **Opaque Response Caching & Missing User+Workspace Namespacing (`P5A-PWA-01`, `P5A-PWA-02`, `vite.config.ts:54-65`, `offlineCache.ts:13-96`):** Workbox `cacheableResponse.statuses: [0, 200]` caches opaque `status: 0` responses, and `cacheKeyWillBeUsed` / `offlineCache.ts` namespace only by `workspaceId` (defaulting to `"default"`) rather than `${userId}:${workspaceId}`. `offlineCache.ts` also leaks unclosed `IDBDatabase` handles and never enforces `cachedAt` TTL or max-entry eviction.
3. **Install Hook Edge Cases (`P5A-PWA-03`, `usePwaInstall.ts:8-44`):** `installed` ignores `display-mode: standalone` / `navigator.standalone`, and dismissed `BeforeInstallPromptEvent` instances are not cleared, throwing `InvalidStateError` on retry.
4. **Zero Route Code Splitting (`P5A-RTE-01`, `P5A-RTE-03`, `App.tsx:17-28, 47-57`):** `App.tsx` statically imports all 11 pages (including `AdminPortalPage`, `ScanAddPage` + `react-easy-crop`, `SettingsPage`, `CollectionPage`) into the public landing bundle, and the `api.me()` effect lacks unmount cancellation.
5. **Frontend Dependency CVEs (`P10-SEC-01`):** `cross-spawn`, `glob`, and `minimatch` transitive vulnerabilities appear in `npm audit` when checked at `--audit-level=moderate`.

## What Changes
- **MODIFIED (`pwa-progressive-and-offline-appraisal`):**
  - Await `purgeClientVaultCaches()` in `handleLogout()` and on `api.me()` auth failure (`401`/expired token), and clear `activeWorkspaceId` and `queryClient`.
  - Namespace Workbox cache keys and `offlineCache.ts` IndexedDB keys by `userId + workspaceId`, stop caching opaque `status: 0` responses (`statuses: [200]` only), memoize/close `IDBDatabase` handles, and enforce TTL + max-entry eviction.
  - Fix `usePwaInstall` standalone detection and `deferredPrompt` cleanup, add `React.lazy` + `<Suspense>` route code splitting and `api.me()` cancellation in `App.tsx`, and resolve `cross-spawn`/`glob`/`minimatch` CVEs in `frontend/package-lock.json`.

## Impact
- Affected capabilities: `pwa-progressive-and-offline-appraisal`
- Affected files: `frontend/src/App.tsx`, `frontend/src/lib/offlineCache.ts`, `frontend/src/hooks/usePwaInstall.ts`, `frontend/vite.config.ts`, `frontend/package.json`, `frontend/package-lock.json`
