## 1. Backend & Data Integrity Fixes
- [ ] 1.1 Add `lock_market_value: bool | None = None` to `ItemPatch` in `backend/apps/catalog/api.py`, update `valued_at` only when `market_value_unit` changes, and fix `bulk_update_items` `clear_slab` to restore `CARD` for card grading services.
- [ ] 1.2 Update `ItemDetailPage` lock toggle to send `{ lock_market_value: !isLocked }`, refactor `handleSaveEdit` to send dirty-field diffs only, and update `purchase_price` label to `"Purchase Price / Total Cost Basis ($)"` with per-unit helper text.
- [ ] 1.3 Key `<ItemDetailContent key={id} id={id} />` and all child valuation/spec cards by `item.id` to reset all local state on `/items/:id` transitions.
- [ ] 1.4 Fix `ValuationBreakdownCard` double-sign (`+-5.2%`), `GOLDBACK_EXCHANGE` / `SOURCE_LABELS`, falsy-zero checks, `BanknoteSpecsCard` legacy `friedberg`/`pick` & `signatures` cleanup, `NumismaticSpecsCard` guarded `Array.isArray(patterns)` parsing, and wrap all spec card saves in `try/catch`.

## 2. 10k+ Collection Scalability & Bulk Action Safety
- [ ] 2.1 Add pagination (`limit`, `cursor`/`page`, `total_count`) to `GET /api/v1/catalog/items` and migrate `CollectionPage` to `useInfiniteQuery` + `@tanstack/react-virtual` for Grid, Table, and Grouped views.
- [ ] 2.2 Debounce search `q` (250–300ms) with `AbortSignal`, gate `groupedHierarchy` on `viewMode === "grouped"`, and memoize `flattenContainers`.
- [ ] 2.3 Prune hidden `selectedIds` when filters change, fix `allSelected` to check visible membership, and add `ConfirmDialog` for single/bulk `"Remove Slab / Mark Raw"` and `"Bulk Delete"`.

## 3. Media Refresh, Appraisal Polling, Print & Component Decomposition
- [ ] 3.1 Replace `activePhotoUrl` with immutable `activePhotoId` in `ItemDetailPage` and implement `<SignedImage />` with cooldown-bounded `onError` query invalidation and fallback UI.
- [ ] 3.2 Replace manual `setInterval` appraisal polling with backoff-aware React Query `useQuery` (`1500->3000->5000ms`, `refetchIntervalInBackground: false`, error/timeout stops, `job.item_id === id` check, `?job=` cleanup, `["items"]` invalidation) and update `AppraisalProgressBanner` status icons/dismiss/retry.
- [ ] 3.3 Scope React Query keys by `workspace?.id` and IndexedDB `offlineCache` by `${userId}:${workspaceId}:${itemId}`, and fix `fromCache` stale-data banner without overwriting IndexedDB on 5xx errors.
- [ ] 3.4 Fix `@media print` dark-mode contrast, `break-inside: avoid`, eager image loading before `window.print()`, expose `/export/insurance-report`, and defer `URL.revokeObjectURL` by 10s.
- [ ] 3.5 Decompose `ItemDetailPage.tsx` and `CollectionPage.tsx` into modular components and add unit/integration tests covering lock toggle, dirty-field PATCH, route transitions, virtualized pagination, signed media refresh, and polling backoff.
