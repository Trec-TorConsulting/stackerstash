# Change: Fix Collection & Item Detail Scalability, Data Integrity, Media Refresh, Polling, and Print Reporting

## Why
Audit Pod 7A identified critical data-integrity, scalability, and reliability defects across `frontend/src/pages/CollectionPage.tsx` (998 LOC), `frontend/src/pages/ItemDetailPage.tsx` (1,916 LOC), and the 7 valuation/spec components (`frontend/src/components/valuation/*.tsx`):
- **Broken "Lock Market Value" & Clobbered `valued_at` (`P7A-DATA-01`):** `ItemDetailPage.tsx:798-808` sends `specs_provenance`, which `ItemPatch` (`backend/apps/catalog/api.py:165-223`) silently drops while toasting `"Item updated."`; meanwhile `handleSaveEdit` (`455-487`) sends all fields unconditionally, resetting `valued_at` to today and locking AI `title`/`estimated_grade` as `"USER"`.
- **Cost Basis Label vs Lot-Total Math (`P7A-DATA-02`):** `ItemDetailPage.tsx:1393-1395` labels `purchase_price` as `"Purchase Price / Unit ($)"`, while backend P&L (`models.py:390-393`, `services.py:1073-1113`) treats `purchase_price` as lot total—distorting P&L by `quantity`.
- **Cross-Item State Leakage (`P7A-DATA-03`):** Navigating between `/items/:id` routes (e.g., Duplicate Item or Back/Forward) preserves `editForm`, `isEditing`, `activePhotoUrl`, `offlineFallback`, `activeJob`, and child card state, risking silent overwrite of Item B with Item A's data.
- **Hidden Bulk Selections & Unconfirmed Slab Removal (`P7A-DATA-04`):** `CollectionPage.tsx:69, 255` retains hidden `selectedIds` across filter changes, uses `selectedIds.size === items.length` for `allSelected`, and fires `"Mark Raw (Remove Slab)"` without confirmation (and backend `bulk_update_items` turns `CARD` slabs into `COIN`).
- **10k+ Scalability Cliff (`P7A-PERF-01`):** `CollectionPage.tsx:77-110, 840-982` fetches the entire workspace catalog without pagination, renders unvirtualized DOM nodes, and fires uncancelled keystroke searches.
- **Signed Media Expiry & Photo Rotation Bug (`P7A-REL-01`):** 1–2h signed URLs (`backend/config/media_signing.py:15`) lack `onError` refresh, and storing ephemeral `activePhotoUrl` instead of `activePhotoId` causes rotating photo #2 to rotate photo #1 after a refetch.
- **Polling Storms & Dark-Mode Print Failures (`P7A-REL-02`, `P7A-PRN-01`):** Appraisal polling (`ItemDetailPage.tsx:244-262`) churns intervals every 1.2s, ignores errors/visibility/offline/`?job=` validation, and omits `["items"]` invalidation; `CollectionPage` printouts render light text on white paper with lazy-loaded blank images, and synchronous `URL.revokeObjectURL` breaks Safari/iOS downloads.

## What Changes
- Add `lock_market_value: bool | None` to `ItemPatch`, update `ItemDetailPage` lock toggle to use it, and refactor `handleSaveEdit` to send dirty-field diffs only.
- Update `purchase_price` label to `"Purchase Price / Total Cost Basis ($)"` with per-unit helper text when `quantity > 1`.
- Key `<ItemDetailContent key={id} />` and all child valuation/spec cards on `item.id` to eliminate cross-item state leakage, and split `ItemDetailPage` and `CollectionPage` into cohesive modules.
- Prune hidden `selectedIds` on filter change, fix `allSelected` membership check, add `ConfirmDialog` for slab removal and bulk delete, and restore `CARD` category in backend `bulk_update_items` `clear_slab`.
- Implement cursor/page pagination on `GET /api/v1/catalog/items`, `useInfiniteQuery` + `@tanstack/react-virtual` in `CollectionPage`, 250–300ms debounced search with `AbortSignal`, and workspace/user-scoped React Query & IndexedDB caches (`P7A-SEC-02`).
- Replace `activePhotoUrl` with `activePhotoId`, add `<SignedImage />` with cooldown-bounded `onError` refresh, replace manual `setInterval` polling with backoff-aware React Query `useQuery`, and fix `@media print` styles, `/export/insurance-report` wiring, and deferred `URL.revokeObjectURL`.

## Impact
- **Affected specs:** `catalog-inventory`, `valuation-analytics`
- **Affected code:** `backend/apps/catalog/api.py`, `frontend/src/pages/CollectionPage.tsx` (split), `frontend/src/pages/ItemDetailPage.tsx` (split), `frontend/src/components/valuation/*.tsx`, `frontend/src/lib/offlineCache.ts`, `frontend/src/index.css`
