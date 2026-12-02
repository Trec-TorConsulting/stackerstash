# catalog-inventory Delta Specification

## MODIFIED Requirements

### Requirement: Polymorphic item cataloging
The system SHALL validate all `ItemIn` and `ItemPatch` payloads against model `TextChoices` enums and numeric bounds (`weight_value >= 0`, `0 <= purity <= 1`, `market_value_unit >= 0`), reject or ignore system-managed fields (`ai_enrichment_pending`, `ai_confidence`, `photo_verification_status`, `photo_verification_notes`, `valuation_source`, `is_estimate`) via an explicit editable-field allowlist instead of raw `setattr`, wrap quota-consuming mutations in `transaction.atomic()` with `select_for_update()` on the workspace owner, enforce a case-insensitive `Lower("cert_number")` unique constraint per workspace (returning HTTP 409 on conflict), and truncate duplicated item titles to 200 characters.

#### Scenario: Concurrent item creation cannot bypass tier quota or duplicate cert numbers
- **WHEN** two concurrent requests attempt to create active items at the tier limit or with `cert_number` differing only in case (`"pcgs-1"` vs `"PCGS-1"`)
- **THEN** `select_for_update()` serializes the quota check and the functional `Lower("cert_number")` constraint rejects the duplicate with HTTP 409

#### Scenario: System-managed fields cannot be mass-assigned on create or patch
- **WHEN** an editor sends `photo_verification_status="VERIFIED"` or `ai_confidence=1.0` in `POST /items` or `PATCH /items/{id}`
- **THEN** the explicit field allowlist ignores/rejects those fields and invalid enum or negative numeric values fail with HTTP 422

#### Scenario: Catalog a 1kg copper bar or Geiger silver slab
- **WHEN** a user creates a Bars/Ingots item with metal type Copper or Silver, weight, purity, mint/refiner, and optional assay serial number
- **THEN** the system persists the item with normalized troy-ounce and gram metal weight for valuation

#### Scenario: Catalog a paper banknote
- **WHEN** a user creates a Paper Currency item with country, denomination, series year, serial number, and grade or PMG/PCGS Banknote certification
- **THEN** the system persists the banknote record with zero bullion melt weight and searchable serial/series metadata

#### Scenario: Catalog a trading or Pokémon card
- **WHEN** a user creates a `CARD` item with franchise/game, set name, card number, rarity, finish/parallel, edition, and optional raw condition or PSA/BGS/CGC/SGC/TAG certification
- **THEN** the system persists the card record with zero bullion melt weight and searchable card metadata

#### Scenario: Catalog a graded slab
- **WHEN** a user creates a Graded Slab item with grading service (PCGS, NGC, PMG, CACG, ANACS, PSA, BGS, CGC, SGC, TAG, etc.), certification number, and numeric or adjectival grade
- **THEN** the system stores the certification tuple and enables cert verification links and lookups

#### Scenario: Prevent duplicate slab certification/barcode numbers per workspace
- **WHEN** a user creates or updates an item with a non-empty `cert_number` that already exists in the same workspace (case-insensitive, trimmed)
- **THEN** the system rejects the request with `409 Conflict` and enforces uniqueness at the database level via `uniq_workspace_cert_number` (while allowing empty `cert_number` values and identical `cert_number` values across different workspaces)

#### Scenario: System-managed fields and invalid enums rejected on item create or update
- **WHEN** a caller sends `POST /api/v1/catalog/items` or `PATCH /api/v1/catalog/items/{item_id}` with `ai_confidence`, `photo_verification_status`, an invalid `category` enum, or `purity > 1`
- **THEN** the system rejects invalid enums/bounds with HTTP 400/422 and ignores or rejects system-managed fields instead of applying raw `setattr`

### Requirement: Hierarchical containers and storage locations
The system SHALL detect container parent cycles in `_assert_no_container_cycle()` by loading `(id, parent_id)` for the workspace in a single query rather than traversing `current.parent` in an N+1 loop.

#### Scenario: Deep container cycle check executes a single workspace query
- **WHEN** an editor updates a container's `parent_id` in a workspace with nested containers
- **THEN** cycle detection loads all workspace `(id, parent_id)` pairs in one query

#### Scenario: Assign tube of coins to a safe
- **WHEN** a user creates a "Monster Box" or "Safe" location, nests a "Tube of 20 Silver Eagles" inside it, and assigns coins or a quantity-20 tube item to it
- **THEN** the system displays the nested hierarchy and rolls up item count and total value to the parent container

### Requirement: Multi-photo attachment and gallery view
The system SHALL enforce a partial unique constraint on `ItemPhoto(item)` where `is_primary=True`, lock the parent `CollectionItem` with `select_for_update()` during photo upload/primary/delete mutations, add a composite `(item, label)` index, defer physical storage deletion to `transaction.on_commit(...)` backed by a `post_delete` signal, and use IP-pinned HTTP transport with image format/pixel limits for remote CSV photo downloads.

#### Scenario: Concurrent primary photo updates preserve single primary invariant
- **WHEN** two concurrent requests upload or promote primary photos on the same `CollectionItem`
- **THEN** `select_for_update()` and the partial unique constraint guarantee at most one `is_primary=True` photo exists and rolled-back deletes never orphan or prematurely erase storage files

#### Scenario: Upload obverse and reverse photos
- **WHEN** a user attaches an obverse photo and a reverse photo to an item and marks obverse as primary
- **THEN** the gallery view renders the obverse thumbnail and the item detail view displays all attached photos in order

#### Scenario: Shape-aware background removal and tight cropping for bars and notes
- **WHEN** background removal runs on a `BAR`, `PAPER`, or banknote slab (`PMG`/`PCGS_BANKNOTE`) photo—including over a dark or textured mat—or when the user triggers **Clean Background**
- **THEN** the system uses LAB border-saliency GrabCut seeding, detects the tight oriented rectangle, and applies an anti-aliased rounded-rectangle alpha cutout (`0.075` corner ratio for bars, `0.015` for notes) before cropping tightly

#### Scenario: Dual-mode presentation for graded coin slabs
- **WHEN** a user uploads photos of a graded coin slab (PCGS, NGC, ANACS, CACG) with clean cutout enabled
- **THEN** the system generates a perspective-corrected rectangular cutout of the complete slab with tabletop background removed, AND extracts a centered circular alpha cutout of the enclosed coin for the primary gallery thumbnail and quick view

#### Scenario: Homography perspective deskewing for paper currency and notes
- **WHEN** a user uploads a photo of a paper banknote, world currency, or Goldback
- **THEN** the system detects the four corners of the banknote, applies a perspective homography warp to produce a flat, orthogonal rectangle, trims excess tabletop clutter, and outputs a transparent PNG/WebP with anti-aliased edges

#### Scenario: Rounded-corner clipping for bullion bars and cards
- **WHEN** a photo of a precious metal bar or trading card is processed
- **THEN** the system detects the rectangular boundary, applies an anti-aliased rounded-corner mask matching the item's physical corner radius, and replaces surrounding surfaces with alpha transparency

### Requirement: Sorting, filtering, and search
The system SHALL enforce server-side pagination (`limit`/`offset`, max 200 items per page) and SQL-level sorting and `tag` filtering in `list_items`, backed by a composite `(workspace, -created_at)` index on `CollectionItem`, and compute `compute_portfolio_summary` totals/breakdowns via SQL aggregations.

#### Scenario: Large workspace listing paginates and filters in SQL
- **WHEN** a client queries `GET /catalog/items` with `limit`, `offset`, `tag`, and `sort`
- **THEN** filtering, sorting, and pagination execute in PostgreSQL without loading the full workspace into Python memory

#### Scenario: Sort by most valuable items
- **WHEN** a user selects sort by current value descending in the collection view
- **THEN** the system returns items ordered from highest to lowest current estimated value with images visible

#### Scenario: Filter by sub-category and graded status
- **WHEN** a user filters the collection by primary sort category `Coins`, sub-category `Mexico`, and graded status `Graded`
- **THEN** the system returns only graded coin items (including coin slabs) whose sub-category is `Mexico`

### Requirement: Bulk CSV import and insurance/estate export
The system SHALL stream `export_items_csv`, `export_items_json`, and `export_insurance_report` via `StreamingHttpResponse` with `.iterator(chunk_size=500)`, escape CSV formula prefixes even after leading whitespace/newlines, enforce `MAX_CSV_ROWS` and `MAX_CSV_COLUMNS` limits, preload existing `cert_number`s in one query, unify `import_items_csv` onto `import_mapped_csv`, and restrict global `TaxonomyNode` seeding to staff/superusers.

#### Scenario: Large CSV/JSON exports stream without buffering entire workspace
- **WHEN** an editor exports a 10,000-item workspace as CSV, JSON, or insurance report
- **THEN** the backend streams chunks via `StreamingHttpResponse` with `.iterator(chunk_size=500)` and escapes formula triggers including `" =CMD()"`

#### Scenario: Bulk import from CSV
- **WHEN** a user uploads a valid CSV file of holdings (coins, bullion, notes, or trading cards) and confirms the column mapping preview
- **THEN** the system creates the corresponding items in the user's active workspace and reports any row-level validation errors
