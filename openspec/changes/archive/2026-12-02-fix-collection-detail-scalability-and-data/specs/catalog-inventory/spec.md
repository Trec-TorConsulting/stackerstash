## ADDED Requirements

### Requirement: Paginated and virtualized 10k+ collection browsing with safe bulk selection
The system SHALL paginate `GET /api/v1/catalog/items`, virtualize Collection Grid/Table/Grouped views, debounce search with `AbortSignal`, prune hidden `selectedIds` on filter changes, and require `ConfirmDialog` for slab removal and bulk delete.

#### Scenario: Large collection paginates and virtualizes cleanly
- **WHEN** a workspace contains 10,000+ items and a user opens `/collection` or types in the search bar
- **THEN** `CollectionPage` fetches paginated slices via `useInfiniteQuery`, virtualizes visible rows, debounces `q` with `AbortSignal`, and restores `CARD` for card slabs on `clear_slab`

#### Scenario: Filter changes prune hidden bulk selections and require confirmation
- **WHEN** a user selects items, changes filters, or triggers `"Mark Raw (Remove Slab)"` or `"Delete Selected"`
- **THEN** hidden IDs are pruned, `allSelected` checks visible membership, and destructive actions require `ConfirmDialog`

### Requirement: Isolated Item Detail state, immutable photo identity, and dark-mode print reliability
The system SHALL reset all local state on `/items/:id` transitions, track active photos by immutable `photo.id` with `<SignedImage />` `onError` refresh, render high-contrast `@media print` insurance reports, and defer `URL.revokeObjectURL`.

#### Scenario: Route transition between items resets all local state
- **WHEN** a user navigates from `/items/A` to `/items/B` via Duplicate Item or browser history
- **THEN** `editForm`, `isEditing`, `activePhotoId`, `offlineFallback`, `activeJob`, and spec card states reset cleanly for Item B

#### Scenario: Signed media expiry and print/download reliability
- **WHEN** a signed `/media/s/...` URL expires, a user rotates photo #2, or a user prints/exports from `/collection`
- **THEN** `<SignedImage />` triggers a cooldown-bounded query refresh, rotation targets `activePhotoId`, `@media print` renders dark text on white with eager images, and `URL.revokeObjectURL` is deferred by 10 seconds
