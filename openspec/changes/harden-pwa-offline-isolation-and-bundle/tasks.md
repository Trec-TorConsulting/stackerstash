# Tasks: Harden PWA Offline Tenant Isolation, Bundle Code-Splitting, and Frontend Dependencies

## 1. Auth Lifecycle & Cache Purge
- [ ] 1.1 Update `handleLogout()` in `frontend/src/App.tsx:91-97` to `await purgeClientVaultCaches()` before completing logout.
- [ ] 1.2 Update `api.me()` `.catch()` in `frontend/src/App.tsx:47-57` to clear `activeWorkspaceId` and `queryClient`, `await purgeClientVaultCaches()`, and guard state updates with an unmount cancellation flag.

## 2. Workbox & IndexedDB Isolation
- [ ] 2.1 Update `frontend/vite.config.ts:54-65` to set `cacheableResponse: { statuses: [200] }` (removing `0`) and namespace `cacheKeyWillBeUsed` by `${userId}:${workspaceId}`.
- [ ] 2.2 Update `frontend/src/lib/offlineCache.ts:13-96` to namespace keys by `${userId}:${workspaceId}`, reuse/close `IDBDatabase` connections cleanly, enforce a 7-day `cachedAt` TTL on reads, and cap stored entries.

## 3. PWA Install Hook, Code Splitting & Dependency CVEs
- [ ] 3.1 Update `frontend/src/hooks/usePwaInstall.ts:8-44` to detect standalone mode on init and always clear `deferredPrompt` in `finally`.
- [ ] 3.2 Convert heavy/authenticated route imports in `frontend/src/App.tsx:17-28` to `React.lazy()` wrapped in `<Suspense>`.
- [ ] 3.3 Resolve `cross-spawn`, `glob`, and `minimatch` CVEs in `frontend/package.json` / `frontend/package-lock.json` and verify `npm audit --audit-level=moderate`.

## 4. Verification
- [ ] 4.1 Add Vitest unit tests for awaited logout cache purge, 401/expired `api.me()` cache purge, `userId:workspaceId` IndexedDB isolation & TTL eviction, and `usePwaInstall` prompt cleanup.
- [ ] 4.2 Run `npm audit --audit-level=moderate`, `npx tsc --noEmit`, `npm test`, and `npm run build` in `frontend/` to verify split chunks and 100% coverage.
