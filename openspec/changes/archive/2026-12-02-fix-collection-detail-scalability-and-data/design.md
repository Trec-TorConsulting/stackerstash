## Context
Pod 7A audited `CollectionPage.tsx` (998 LOC), `ItemDetailPage.tsx` (1,916 LOC), and 7 valuation/spec cards, uncovering data-corruption bugs (`P7A-DATA-01..04`), 10k+ scalability bottlenecks (`P7A-PERF-01`), media/polling fragility (`P7A-REL-01..03`), and print/export defects (`P7A-PRN-01`).

## Goals / Non-Goals
- **Goals:**
  - Make "Lock Market Value", dirty-field edits, and lot-total cost basis financially and structurally accurate.
  - Eliminate cross-item state bleed on `/items/:id` and hidden-selection bulk deletes on `/collection`.
  - Scale `/collection` to 10,000+ items via backend pagination + `@tanstack/react-virtual`.
  - Harden signed media refresh, appraisal polling, offline cache isolation, and print/Safari downloads.
- **Non-Goals:**
  - Re-architecting the backend valuation engine itself; changes to backend are limited to `ItemPatch.lock_market_value`, `bulk_update_items` `clear_slab` `CARD` restoration, and `list_items` pagination.

## Decisions
1. **Market Value Lock & Dirty-Field Diff (`P7A-DATA-01`):**
   - Add `lock_market_value: bool | None = None` to `ItemPatch` (`backend/apps/catalog/api.py`), toggling `specs_provenance["market_value_unit"] = "USER"` without allowing arbitrary client `specs_provenance` forging.
   - Refactor `handleSaveEdit` to diff against `initialEditForm` and only PATCH changed fields; on backend, only update `valued_at` when `market_value_unit` actually changes.
2. **ItemDetail & Collection Decomposition (`P7A-DATA-03`, `P7A-ARCH-01`):**
   - Wrap detail view in `<ItemDetailContent key={id} id={id} />` and pass `key={item.id}` to all spec/valuation cards.
   - Split `ItemDetailPage` into `ItemHeader`, `ItemPhotoGallery`, `PhotoLightbox`, `ItemKpiRow`, `ItemMetadataCard`, `ItemEditForm`, and `useAppraisalJob`.
   - Split `CollectionPage` into `CollectionFilterBar`, `CollectionBulkBar`, `CollectionItemCard`, `CollectionGroupedView`, and `CollectionTableView`.
3. **10k+ Pagination & Virtualization (`P7A-PERF-01`):**
   - Add cursor/page pagination (`limit`, `cursor`/`page`, `total_count`) to `GET /api/v1/catalog/items` with SQL `ORDER BY`.
   - Use `useInfiniteQuery` + `@tanstack/react-virtual` in `CollectionPage`, 250–300ms debounced `q` with `AbortSignal`, and `useMemo` on `flattenContainers` and `groupedHierarchy` (only when `viewMode === "grouped"`).
4. **Media, Polling & Offline Isolation (`P7A-REL-01`, `P7A-REL-02`, `P7A-SEC-02`):**
   - Replace `activePhotoUrl` with `activePhotoId: string | null`. Add `<SignedImage />` with `max 1` refetch per 60s cooldown on `onError`.
   - Replace `setInterval` polling with `useQuery` (`refetchInterval` backoff `1500 -> 3000 -> 5000ms`, `refetchIntervalInBackground: false`, stop on `401`/`403`/`404`/3 errors/3m timeout, validate `job.item_id === id`, clear `?job=`, invalidate `["items"]`).
   - Scope all React Query keys by `workspace?.id` and IndexedDB `offlineCache` by `${userId}:${workspaceId}:${itemId}`; never overwrite IndexedDB when `fromCache === true`.
5. **Print & Export (`P7A-PRN-01`):**
   - Add `@media print` overrides in `frontend/src/index.css` (`#0f172a` text, `#ffffff` backgrounds, `break-inside: avoid`), eager image loading before `window.print()`, print insurance header + `/export/insurance-report` action, and `setTimeout(..., 10_000)` before `URL.revokeObjectURL`.

## Risks / Trade-offs
- Cursor pagination changes `GET /api/v1/catalog/items` response shape if not backwards-compatible; return paginated envelope when `limit`/`cursor` is passed (or update all web/mobile consumers together).
