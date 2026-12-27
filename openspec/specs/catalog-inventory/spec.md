# catalog-inventory Specification

## Purpose
Manages polymorphic collectible and bullion items (coins, paper banknotes, bars, Geiger slabs, rounds, flippers, graded slabs), hierarchical storage containers, multi-photo attachments, and sortable gallery/list views.

## Requirements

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

### Requirement: Item lifecycle status, tags, and presets
The system SHALL track item status (`IN_COLLECTION`, `FOR_SALE`, `SOLD`, `WISHLIST`), user-defined tags, and quick-add bullion/constitutional silver presets (such as 90% US silver, 1oz .999 silver round, 1kg copper bar) to accelerate bulk entry.

#### Scenario: Mark item as sold
- **WHEN** a user updates an item status to `SOLD` with a sold price and sold date
- **THEN** the system preserves the historical record, computes realized gain/loss, and excludes it from active in-collection totals

### Requirement: Bulk CSV import and insurance/estate export
The system SHALL stream `export_items_csv`, `export_items_json`, and `export_insurance_report` via `StreamingHttpResponse` with `.iterator(chunk_size=500)`, escape CSV formula prefixes even after leading whitespace/newlines, enforce `MAX_CSV_ROWS` and `MAX_CSV_COLUMNS` limits, preload existing `cert_number`s in one query, unify `import_items_csv` onto `import_mapped_csv`, and restrict global `TaxonomyNode` seeding to staff/superusers.

#### Scenario: Large CSV/JSON exports stream without buffering entire workspace
- **WHEN** an editor exports a 10,000-item workspace as CSV, JSON, or insurance report
- **THEN** the backend streams chunks via `StreamingHttpResponse` with `.iterator(chunk_size=500)` and escapes formula triggers including `" =CMD()"`

#### Scenario: Bulk import from CSV
- **WHEN** a user uploads a valid CSV file of holdings (coins, bullion, notes, or trading cards) and confirms the column mapping preview
- **THEN** the system creates the corresponding items in the user's active workspace and reports any row-level validation errors

### Requirement: Grouped category and sub-category collection view
The system SHALL provide a grouped browse mode in the collection view that organizes items under canonical primary categories (`Coins`, `Paper Currency`, `Bars / Ingots`, `Rounds`, `Trading Cards`, `Other`) and nested sub-categories (Country/Origin including `Ancient` for Coins and Paper Currency; Mint/Pourer/Refiner for Bars and Rounds; Franchise/Game/Sport for Trading Cards), displaying item counts and aggregate values per group.

#### Scenario: Browse collection grouped by category and sub-category
- **WHEN** a user selects the grouped category view in the collection page
- **THEN** the system renders collapsible primary category sections (`Coins`, `Paper Currency`, `Bars / Ingots`, `Trading Cards`, etc.) containing nested sub-category groups (e.g., `United States`, `Mexico`, `Ancient`, `Geiger Edelmetalle`, `Pokémon`, `Magic: The Gathering`, `Sports — Baseball`) with item counts and totals

#### Scenario: Graded slabs display Graded badge inside parent category
- **WHEN** a graded coin slab appears under `Coins -> United States`, a PMG banknote appears under `Paper Currency -> United States`, or a PSA slab appears under `Trading Cards -> Pokémon` in the grouped view
- **THEN** the item card displays a visible `Graded` badge alongside its grading service and grade

### Requirement: Manual sort category and sub-category override on items
The system SHALL allow users to view and manually edit an item's primary sort category and sub-category from the item detail view, or reset it to automatic classification.

#### Scenario: User overrides item sub-category
- **WHEN** a user edits an item's sub-category to a custom value (e.g., `Bison Bullion`) and saves
- **THEN** the system persists the new sub-category, sets `sort_override` to true, and places the item under that sub-category in the collection view

### Requirement: Direct circular coin detection and small-denomination slab extraction
The system SHALL detect circular coins and rounds directly on the original image using contrast-enhanced circle detection (`CLAHE` + `HoughCircles` with angular edge coverage and radial LAB contrast) when extracting raw, flipped, or capsuled coins (`COIN`/`ROUND`), and SHALL support smaller-radius coins (`min_r >= 0.13 * slab_w`) inside tall grading slabs (`detect_coin_in_slab`) so dimes, cents, nickels, and quarters are extracted cleanly alongside larger dollars and rounds.

#### Scenario: Proof silver round with dark mirror fields on dark mat
- **WHEN** a user uploads or cleans an `OBVERSE` or `REVERSE` photo of a raw `COIN` or `ROUND` with dark mirror fields or underexposed lighting
- **THEN** `detect_circular_coin` locates the coin's circular rim on the original image and `extract_coin_cutout` produces a tightly cropped, anti-aliased circular PNG preserving the entire coin interior and dropping the surrounding mat or 2×2 holder.

#### Scenario: Small-denomination coin inside a tall grading slab
- **WHEN** a user uploads an `OBVERSE` or `REVERSE` photo of a slabbed dime, cent, nickel, or quarter
- **THEN** `detect_coin_in_slab` detects the smaller coin radius (`>= 0.13 * slab_w`) and extracts the circular coin cutout as `OBVERSE`/`REVERSE` while preserving the full slab as `SLAB_LABEL`.

### Requirement: In-app 90-degree photo rotation
The system SHALL provide a `POST /api/v1/catalog/items/{item_id}/photos/{photo_id}/rotate` endpoint (accepting `degrees` in `{90, 180, 270, -90}`) and a **Rotate 90°** action in the item detail photo viewer so users can correct upside-down or sideways photos without re-uploading.

#### Scenario: Rotating an upside-down coin photo
- **WHEN** an authenticated user triggers **Rotate 90°** on an item photo
- **THEN** the backend rotates the stored image by the requested angle (preserving alpha transparency), updates stored `width` and `height`, and returns the updated `PhotoOut` payload.

### Requirement: Shape-aware background removal and tight cropping for bars and notes
When background removal runs on a `BAR`, `PAPER`, or banknote slab (`PMG`/`PCGS_BANKNOTE`) photo—including items inside a clear plastic sleeve over a dark mat—the system SHALL detect a darker outer rim or irregular contour (`extent < 0.96`, `area_ratio <= 0.94`) via LAB-distance Otsu separation, snap the oriented rounded-rectangle cutout to the inner bar or note, and avoid locking outer mat fringes as definite foreground during RGBA re-cleans or inverted GrabCut masks.

#### Scenario: Goldback note inside a clear plastic sleeve on a dark mat
- **WHEN** background removal runs on a `PAPER` item photographed inside a clear plastic sleeve over a dark textured mat
- **THEN** `detect_rectangular_subject` detects the darker outer sleeve/mat rim and snaps the rounded-rectangle cutout tightly to the inner note.

### Requirement: WebP-first server image storage and dimension cap
The system SHALL encode processed item photos without meaningful alpha transparency as lossy WebP (quality `82`) and cap the maximum output dimension at `1600` pixels on the longest edge, preserving PNG/WebP alpha only when transparency is present.

#### Scenario: Opaque photo uploaded as PNG or high-bitrate JPEG
- **WHEN** a user uploads or imports an opaque PNG or high-resolution JPEG photo
- **THEN** the system resizes the image so its longest edge is at most `1600` pixels and stores the processed image as WebP

#### Scenario: Transparent cutout preserves alpha
- **WHEN** background removal or rotation produces an image with meaningful alpha transparency
- **THEN** the system preserves the alpha channel in the stored output

### Requirement: Photo thumbnail derivative for list and gallery views
The system SHALL generate a WebP thumbnail derivative (maximum `480` pixels on the longest edge, quality `78`) whenever an item photo is uploaded, imported, or rotated, and expose `thumbnail_url` on photo responses and `primary_thumbnail_url` on item list/detail responses.

#### Scenario: Gallery and dashboard render thumbnails
- **WHEN** the collection gallery or dashboard renders item cards
- **THEN** each card requests `primary_thumbnail_url` (falling back to `primary_photo_url` if null) with lazy loading instead of the full-resolution photo

#### Scenario: Item photo rotation updates thumbnail
- **WHEN** a user rotates an item photo via the rotate endpoint
- **THEN** the system regenerates the thumbnail from the rotated image, deletes the superseded image and thumbnail files from storage, and returns the updated `thumbnail_url`

### Requirement: Server-authoritative vault auto-trim and deskew
When an item photo is uploaded with `auto_crop=true` (the default), the server SHALL apply category- and label-aware shape hinting, deskew tilted rectangular subjects, crop tightly to detected subject edges, align Obverse/Reverse dimensions to an existing sibling photo when applicable, apply detail enhancement, and rotate the stored subject to a **content-upright** reading orientation before encoding and thumbnail generation.

#### Scenario: Uploading an uncropped coin or slab photo from intake or item detail
- **WHEN** a client uploads an uncropped photo with `auto_crop=true` for a `COIN`, `BAR`, `PAPER`, or `SLAB` item
- **THEN** the server applies the item's shape hint, deskews tilted rectangular subjects, crops to the detected subject bounds, orients content upright, and stores the enhanced image and 480px thumbnail

#### Scenario: Uploading Obverse and Reverse pair with auto-crop enabled
- **WHEN** the Reverse photo is uploaded with `auto_crop=true` after an Obverse photo already exists for the item
- **THEN** the server aligns the Reverse crop box and aspect ratio to match the Obverse sibling's dimensions for uniform vault gallery presentation

#### Scenario: Uploading an assay card or rectangular document photo for a coin item
- **WHEN** a photo with label `ASSAY`, `RECEIPT`, or `SLAB_LABEL`—or for an item whose title/notes indicate an assay card, certificate of authenticity, or proof set—is uploaded with `auto_crop=true`
- **THEN** the server resolves the shape hint to `rect` so cropping frames the entire rectangular card or document rather than collapsing onto an embedded coin

#### Scenario: Upside-down or sideways coin is stored upright
- **WHEN** a client uploads an Obverse or Reverse coin photo (`shape_hint=coin` or coin clean cutout) that is rotated 90°/180°/270° relative to normal reading orientation (e.g. Lincoln bust inverted or Union Shield/`ONE CENT` rolled sideways)
- **THEN** the stored cutout/cropped image is rotated so the design reads upright (portrait-correct for modern US cents) for both Obverse and Reverse independently

### Requirement: Manual crop override bypasses server auto-crop
When an item photo is uploaded with `auto_crop=false`, the server SHALL preserve the uploaded framing without running edge-detection cropping or tilt deskewing, while still normalizing EXIF orientation, enforcing the `1600` pixel dimension cap, applying detail enhancement, and generating the thumbnail derivative.

#### Scenario: Uploading a manually cropped photo
- **WHEN** a client uploads a user-cropped photo with `auto_crop=false`
- **THEN** the server stores the photo with the user's exact framing, capped at `1600` pixels on the longest edge, with a freshly generated thumbnail

### Requirement: Type-tailored item detail overview and valuation hero
The system SHALL tailor the item detail page overview, metadata rows, and valuation hero cards according to the item's category (`COIN`, `BAR`, `ROUND`, `PAPER`, `CARD`, `OTHER`), suppressing non-pertinent fields such that non-bullion items do not display metal weight or zero-melt placeholders.

#### Scenario: Viewing a trading card detail overview
- **WHEN** a user views `ItemDetailPage` for a `CARD` item
- **THEN** the page hides "Metal & Fine Weight", hides the melt value / spot premium card, hides "Denomination", and displays Grade / Condition, Franchise, Set, and Market Value

#### Scenario: Viewing a paper currency detail overview
- **WHEN** a user views `ItemDetailPage` for a `PAPER` item
- **THEN** the page hides "Metal & Fine Weight" (unless metal is present as in a Goldback), hides the melt value hero card, and displays Grade / Condition, Series Year, Denomination, and Serial Number

#### Scenario: Viewing a bullion bar or round detail overview
- **WHEN** a user views `ItemDetailPage` for a `BAR` or `ROUND` item
- **THEN** the page displays Metal & Fine Weight, Live Spot Melt Value, Collector Premium, Refiner/Mint, and Bar/Round Dimensions, and hides Denomination, Card Game, and Banknote fields

### Requirement: Category-scoped item edit and scan-add forms
The system SHALL dynamically scope the visible fields in the item edit modal and scan/add form to the selected category, so users only input attributes relevant to that item type.

#### Scenario: Editing a trading card item
- **WHEN** a user opens the edit modal for a `CARD` item
- **THEN** the form displays card metadata fields (Game, Set Name, Set Code, Card Number, Rarity, Finish, Edition, Language, Raw Condition) and card grading services (PSA, BGS, CGC, SGC, TAG), while hiding metal type, weight value, weight unit, and purity inputs

#### Scenario: Editing a paper currency item
- **WHEN** a user opens the edit modal for a `PAPER` item
- **THEN** the form displays banknote fields (Country, Denomination, Series Year, Series, Serial Number, Mint/Printer) and banknote grading services (PMG, PCGS Banknote), while hiding metal type, weight, and purity (unless explicitly toggled for goldbacks)

#### Scenario: Editing a bullion bar item
- **WHEN** a user opens the edit modal for a `BAR` item
- **THEN** the form displays refiner, metal type, weight, weight unit, purity, and assay serial number, while hiding denomination, card fields, and coin numismatic fields

### Requirement: Category-adaptive photo framing and lightbox zoom
The system SHALL dynamically size item photo viewports in the collection gallery and item detail view according to collectible shape and category (`aspect-[2.5/3.5]` for graded slabs and trading cards, `aspect-[3/2]` for banknotes, and `aspect-square` for coins and rounds), rendered on a neutral high-contrast pedestal backdrop, and SHALL provide a full-screen interactive lightbox supporting high-resolution pan and zoom.

#### Scenario: Viewing a graded slab item detail
- **WHEN** a user opens the item detail page for a PCGS, NGC, or PSA graded slab
- **THEN** the primary photo viewport renders with a tall portrait aspect ratio (`aspect-[2.5/3.5]`) on a neutral high-contrast pedestal, preventing empty letterbox bars and preserving full vertical visibility of the slab label and coin

#### Scenario: Viewing a paper currency item detail
- **WHEN** a user opens the item detail page for a paper banknote
- **THEN** the primary photo viewport renders with a wide landscape aspect ratio (`aspect-[3/2]`), displaying the full note contour without vertical black bars

#### Scenario: Inspecting obverse or reverse details in full-screen lightbox
- **WHEN** a user clicks or taps on the item detail photo
- **THEN** the system opens an interactive full-screen lightbox displaying the full-resolution image with smooth zoom controls and pan capabilities

### Requirement: Server Background Removal and Transparent Cutout Extraction
The server photo ingestion endpoint `/items/{item_id}/photos` SHALL support an optional `remove_background` parameter (defaulting to false) and `shape_hint` parameter, generating transparent PNG cutouts that completely eliminate background surfaces when requested by mobile or web clients, with each cutout rotated to content-upright orientation when confidence is sufficient.

#### Scenario: Photo uploaded with remove_background=true for circular coin
- **WHEN** a client uploads a coin photo with `remove_background=true` and `shape_hint=coin`
- **THEN** the image processing engine detects the circular coin contour, extracts an anti-aliased circular alpha mask via `extract_coin_cutout`, orients the coin content upright, and saves the resulting image as a transparent PNG

#### Scenario: Photo uploaded with remove_background=true for rectangular slab or banknote
- **WHEN** a client uploads a slab or note photo with `remove_background=true` and `shape_hint=rect` or `note`
- **THEN** the image processing engine detects the oriented outer rectangle, applies an anti-aliased rectangular alpha cutout via `extract_rectangular_cutout`, orients content upright, and saves the resulting image as a transparent PNG

#### Scenario: Trading card clean cutout preserves full outer face
- **WHEN** a client uploads a trading card photo with `remove_background=true` and `shape_hint=rect` (including Pokémon/TCG cards with a strong inner rules-text or artwork panel)
- **THEN** the cutout frames the complete outer card border in approximately portrait trading-card aspect (~2.5∶3.5), and MUST NOT collapse onto nested inner panels (attack text boxes, artwork windows, or similar high-contrast insets)

#### Scenario: Trading card clean cutout oriented with top edge up
- **WHEN** a trading card photo is processed with clean cutout / `shape_hint=rect`
- **THEN** the stored card face is rotated so the card’s top (name/header edge) is up, whether the phone captured it sideways or upside-down

### Requirement: Content-upright orientation for Obverse and Reverse faces
Independently for each uploaded face (Obverse/Front and Reverse/Back), after subject isolation (clean cutout or auto-crop), the system SHALL choose a 0/90/180/270° rotation that makes legends and primary design elements reading-upright for the item type. Manual user rotation after processing SHALL remain available and authoritative for that photo.

#### Scenario: Reverse oriented independently of Obverse
- **WHEN** Obverse is captured upright but Reverse is photographed rotated relative to the camera
- **THEN** Reverse is auto-rotated to its own upright orientation without forcing Obverse to change

#### Scenario: Low-confidence orientation leaves image unchanged
- **WHEN** orientation cues are too weak to choose among 90° multiples with adequate confidence
- **THEN** the system leaves the processed framing unrotated (aside from EXIF normalization already applied) rather than guessing randomly, and the user can still manually rotate

### Requirement: Four-image graded coin slab pipeline
When a graded coin slab (category `SLAB` or a non-paper, non-card grading service such as NGC/PCGS/ICG/ANACS/CACG) receives an Obverse or Reverse upload with background removal / clean cutout enabled, the system SHALL derive **two** stored photos from that single capture whenever both layers can be isolated safely: a circular coin-only cutout labeled `OBVERSE` or `REVERSE`, and a full-holder cutout with transparent background labeled `SLAB_FRONT` (from Obverse) or `SLAB_BACK` (from Reverse). Capturing Front and Back therefore yields up to four vault images. When only the holder layer can be isolated safely, the system SHALL store the rectangular holder companion and SHALL NOT store a circular porthole of that holder as the face photo. Coin front (`OBVERSE`) SHALL be primary when present. Paper banknote graders (`PMG`, `PCGS_BANKNOTE`) and trading-card graders SHALL NOT use this dual split.

#### Scenario: Front and Back graded slab intake yields four photos
- **WHEN** a user uploads Front and Back photos for an NGC/PCGS/ICG graded coin slab with clean cutout enabled
- **THEN** the item stores `OBVERSE` (front coin), `REVERSE` (back coin), `SLAB_FRONT` (full front holder), and `SLAB_BACK` (full back holder)

#### Scenario: Coin cutout is near-square; holder cutout stays portrait
- **WHEN** dual extraction succeeds on a tall grading holder containing a circular coin
- **THEN** the coin photo is a near-square transparent circular cutout and the companion slab photo remains taller than it is wide with the desk/mat removed

#### Scenario: PMG note slab does not dual-split
- **WHEN** a PMG or PCGS Banknote item receives an Obverse upload with clean cutout
- **THEN** the system stores a single note/holder cutout as `OBVERSE` and does not create `SLAB_FRONT` or a circular coin crop

#### Scenario: Awkward orientation still keeps rectangular holder
- **WHEN** a PCGS or NGC coin slab is photographed with the coin reading upright while the label is inverted, or with the reverse framed landscape so the label sits beside the coin
- **THEN** dual extract still produces a rectangular `SLAB_FRONT` or `SLAB_BACK` companion (and a coin face only if the enclosed rim is isolated), and the stored face photos are not circular portholes of the holder

### Requirement: Graded slab dual extract never circular-masks the holder
When dual extract runs for a graded coin slab Obverse or Reverse upload, the system SHALL NOT store a circular cutout of the full plastic holder (label and body) as `OBVERSE` or `REVERSE`. A circular face cutout is allowed only when it isolates the enclosed coin rim inside the window.

#### Scenario: Large circle covering label is rejected as coin face
- **WHEN** circular detection returns a disk large enough to include the grading label and outer holder body
- **THEN** that disk is not stored as the `OBVERSE` or `REVERSE` coin cutout

#### Scenario: Holder silhouette kept when coin window fails
- **WHEN** a graded coin slab upload has a detectable rectangular holder but coin-in-window detection fails
- **THEN** the system still stores a rectangular full-holder companion (`SLAB_FRONT` or `SLAB_BACK`) and does not replace it with a round-masked holder

#### Scenario: Dual failure falls back to rectangular slab processing
- **WHEN** dual extract cannot safely produce a coin-only circle or a clean holder cutout for a graded coin slab
- **THEN** the upload path processes the face with rectangular slab cropping rather than coin circular masking

### Requirement: Tight graded-slab isolation on dark textured mats
When clean cutout runs for a graded coin slab on a dark or carbon-fiber mat, the system SHALL store a rectangular holder cutout whose opaque subject is the plastic holder (label + window), with desk/mat outside made transparent. The stored holder image SHALL NOT be the uncropped full camera frame.

#### Scenario: Small PCGS holder on carbon-fiber mat
- **WHEN** an Obverse or Reverse photo of a PCGS coin slab occupying a minority of a dark textured mat is uploaded with clean cutout
- **THEN** the stored `SLAB_FRONT` or `SLAB_BACK` (or sole rectangular face) is cropped tightly to the holder, is taller than it is wide near holder aspect, and has transparent desk outside the holder

#### Scenario: Full-frame recovery is rejected
- **WHEN** rectangular recovery would store an image whose opaque pixels fill essentially the entire frame with phone-portrait aspect and no transparent desk margin
- **THEN** that result is not accepted as a graded-slab holder companion

### Requirement: Omit bad coin circles when the window is missing
When dual extract cannot isolate the enclosed coin rim for a graded coin slab, the system SHALL store the rectangular holder companion without an `OBVERSE`/`REVERSE` circular face, rather than storing a circular mask of desk, plastic, or a holder edge sliver.

#### Scenario: Window miss drops coin face
- **WHEN** dual extract keeps or recovers a rectangular holder but coin-window detection fails or yields only a non-coin circular region
- **THEN** the item stores `SLAB_FRONT` or `SLAB_BACK` without a garbage circular `OBVERSE`/`REVERSE` for that side

### Requirement: Outer-boundary preference for rectangular card detection
When ranking rectangular candidates for `shape_hint=rect` or `slab`, the system SHALL prefer larger outer-card/slab candidates that match expected collectible aspect ranges over smaller high-edge-contrast inset rectangles, and SHALL discard inner-panel winners when a qualifying outer candidate exists.

#### Scenario: Strong inner text panel loses to outer card border
- **WHEN** a portrait trading card image contains both a full outer card contour and a smaller landscape inner text/rules panel with stronger internal edges
- **THEN** rectangular detection selects the outer card contour for cutout and the stored image retains name/artwork regions above the text panel

#### Scenario: Reject landscape inset when portrait outer candidate exists
- **WHEN** the highest raw edge-support score belongs to a landscape inset whose area is substantially smaller than a portrait outer rectangle candidate
- **THEN** the system rejects the inset and uses the outer portrait candidate for clean cutout

### Requirement: CoinSnap-quality cutouts for all covered types
When clean cutout / background removal is enabled, the system SHALL isolate each supported collectible type to CoinSnap-comparable quality: opaque subject with transparent outside (or circular mask on transparent canvas for coins/rounds), no desk/mat texture in margins, full subject rim or outer holder edge preserved, and content-upright orientation when confidence allows.

#### Scenario: Raw coin or round
- **WHEN** a client uploads a raw coin or bullion round with clean cutout and `shape_hint=coin`
- **THEN** the stored image is a centered circular cutout on a transparent square canvas with the full metal rim visible and no flip gasket, desk, or fingers in the opaque region

#### Scenario: Graded coin slab four-image path
- **WHEN** a graded coin slab Obverse/Reverse pair is uploaded with clean cutout
- **THEN** the system stores coin-only circular cutouts and full-holder cutouts without opaque desk corners, per the graded dual-split rules

#### Scenario: Goldback or Silverback note
- **WHEN** a Goldback or Silverback (or sleeved note) is uploaded with clean cutout and note-appropriate shape hint
- **THEN** the stored image is a deskewed rectangular note cutout with transparent outside and no mat texture along the frame edge

#### Scenario: Trading card outer face
- **WHEN** a trading card is uploaded with clean cutout and `shape_hint=rect`
- **THEN** the cutout preserves the full outer card face (not an inner art/text panel only) with transparent outside

#### Scenario: Frack card
- **WHEN** a Frack card (collector card containing fractional precious metal) is uploaded with clean cutout
- **THEN** the cutout preserves the full card face including the metal window/insert region and excludes desk background

#### Scenario: Flip or 2x2 holder
- **WHEN** a coin in a soft flip or 2x2 is uploaded with clean cutout
- **THEN** the system isolates the coin (circular) when the coin is the intended subject, or the flip outline when flip packaging is the intended subject as indicated by taxonomy/shape hint, without leaving desk opaque in the margins

#### Scenario: Bar or ingot including premium brands
- **WHEN** a bar or ingot (including Geiger, Valcambi, or similar premium brands) is uploaded with clean cutout and `shape_hint=bar` or rect
- **THEN** the cutout is a tight rectangular isolation that keeps brand stamps, serials, and assay markings readable and excludes the desk

#### Scenario: Graded trading-card slab
- **WHEN** a PSA/BGS/CGC (or similar) graded trading card slab is uploaded with clean cutout
- **THEN** the system stores a full-holder rectangular cutout with transparent outside (not dual-splitting into a circular coin crop)

### Requirement: Collection browse by taxonomy path
The collection gallery and list views SHALL support grouping and filtering by hierarchical taxonomy path in addition to legacy category filters.

#### Scenario: Nested browse
- **WHEN** a user opens the grouped collection view
- **THEN** the UI can navigate Main → Sub → deeper taxonomy levels with item counts at each node

#### Scenario: Path filter
- **WHEN** a user filters to `Bars / Ingots / Geiger Edelmetalle`
- **THEN** only items assigned under that path (or descendants) are shown

### Requirement: Tenant isolation for CertLookupCache and TaxonomyNode
The system SHALL require a non-nullable `workspace` on `CertLookupCache` (including inside `identify_images()`), restrict `POST /api/v1/catalog/taxonomy/seed` to staff/superusers, and prevent user inputs or LLM outputs from creating global `TaxonomyNode` rows.

#### Scenario: Vision identification scopes CertLookupCache strictly to active workspace
- **WHEN** `identify_images()` looks up or stores a certification cache entry
- **THEN** `lookup_cert_cache()` and `store_cert_cache()` require a non-null `workspace` and never read from or write to a shared global `workspace=None` bucket

#### Scenario: Workspace editor or LLM fallback cannot pollute global TaxonomyNode tree
- **WHEN** a workspace editor creates/updates an item with a custom `taxonomy_path`, calls `POST /api/v1/catalog/taxonomy/seed`, or triggers Ollama auto-sort
- **THEN** `POST /taxonomy/seed` denies non-staff callers with HTTP 403 and custom/LLM paths never insert rows into the shared global `TaxonomyNode` table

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

### Requirement: Carrier-aware insurance scheduling and evidence flags
The system SHALL evaluate active vault items against a configurable `InsurancePolicyProfile` (carrier preset, policy limit, single-item scheduling threshold, and acquisition reporting window) and flag items exceeding the threshold or missing `RECEIPT` / `OBVERSE` / `REVERSE` evidence.

#### Scenario: Flagging an unscheduled $7,500 gold coin under Collect Insure preset
- **WHEN** a vault uses the `Collect Insure ($5,000 threshold)` preset and contains a `$7,500` Double Eagle without a `RECEIPT` photo
- **THEN** the Insurance Compliance view flags the item as `Requires Scheduling` and `Missing Receipt Evidence`

### Requirement: Item API exposes thorough attribution and paper catalog fields
The system SHALL include on item read/write schemas the thoroughness fields collectors need when present on the model—at minimum structured variety/error attributions (`vam_number`, `fs_number`, `breen_number`, `overton_number`, `snow_number`, `error_type`), paper catalog numbers (`friedberg_number`, `pick_number`), `fancy_serial_tags`, and key-date status (`is_key_date` or equivalent documented attribute)—alongside existing numismatic spec fields and `specs_provenance`.

#### Scenario: Item detail API returns variety attributions
- **WHEN** a client fetches an item that has `vam_number` and `fs_number` set
- **THEN** `ItemOut` includes those fields with the stored values

#### Scenario: Client can patch Friedberg and fancy serial tags
- **WHEN** an authorized editor PATCHes `friedberg_number` and `fancy_serial_tags` on a paper item
- **THEN** the values persist and subsequent GET returns them

### Requirement: Item detail UI presents the thorough field set
The system SHALL render hydrated and user-editable thoroughness fields in the appropriate Item Detail specs panel (numismatic, banknote, or card), including key-date indication, variety/error attributions when relevant, mintage/physical specs, paper catalog/serial intelligence, and visible provenance or source hints where the product already surfaces provenance.

#### Scenario: Numismatic panel shows key-date and VAM
- **WHEN** a collector views a Morgan Dollar item with `is_key_date` and `vam_number` populated
- **THEN** the Numismatic Specs panel displays key-date status and the VAM attribution

#### Scenario: Banknote panel shows Friedberg and fancy serial tags
- **WHEN** a collector views a paper item with Friedberg number and fancy serial tags
- **THEN** the Banknote Specs panel displays both

### Requirement: Fine weight on every priced metal item
The system SHALL store a positive fine troy-ounce weight for every item whose metal is gold, silver, platinum, palladium, or copper. The stored weight SHALL accept 1/2000 troy ounce (0.0005) and SHALL accept 1 kilogram and heavier, in troy ounces, grams, kilograms, or avoirdupois ounces. Quantity multiplies that per-piece weight for lot totals.

#### Scenario: Micro round keeps its stamped fraction
- **WHEN** a user saves a round stamped 1/2000 ozt of gold
- **THEN** the item stores 0.0005 troy ounces of gold and does not round that weight to zero

#### Scenario: Kilogram bar keeps its mass
- **WHEN** a user saves a 1 kilogram copper bar
- **THEN** the item stores 1 kilogram and a fine troy-ounce equivalent used for melt

### Requirement: Vault shows the metal weight
The system SHALL show the fine weight, and the unit the user entered, on the vault list and the item page for every item that has one.

#### Scenario: Collector scans the vault
- **WHEN** a user opens the vault and an item has a fine silver weight
- **THEN** that row shows the silver weight

### Requirement: Ordinary paper and cards do not need a metal weight
The system SHALL NOT require a metal weight for a fiat paper note or a trading card whose metal is none. Saving those items SHALL NOT invent a gold, silver, platinum, palladium, or copper weight.

#### Scenario: Federal Reserve note is saved
- **WHEN** a user saves a paper note with metal none
- **THEN** the item saves without a fine metal weight and is not listed as a missing-weight metal item

### Requirement: Circulating coin in a 2x2 crops to the coin
A circulating coin in a soft flip or 2x2, uploaded with clean cutout or automatic crop, SHALL be stored as that coin with the full rim inside the frame. The cardboard SHALL NOT become the stored subject only because the coin is smaller than the holder or because handwriting surrounds the window.

#### Scenario: Cent smaller than the flip
- **WHEN** an Obverse or Reverse photo of a Lincoln cent in a 2x2 is uploaded with automatic crop or clean cutout and a coin shape hint
- **THEN** the stored image is the cent, the rim and the date region are inside the frame, and cardboard and desk are outside the coin

#### Scenario: Handwritten flip label does not keep the cardboard
- **WHEN** the cardboard around the window has handwriting or a price and the piece is a circulating coin
- **THEN** the stored face is still the coin cutout

#### Scenario: Assay card or proof set keeps the rectangle
- **WHEN** the photo is an assay card, certificate of authenticity, or proof set
- **THEN** cropping keeps the rectangular card and does not punch out a printed coin

### Requirement: Whole-item auto-update lock
The system SHALL persist an `is_locked` boolean flag (defaulting to `false`) on `CollectionItem`, allow editors and owners to toggle it via the item update API, and expose the lock toggle in Web and Mobile item detail views.

#### Scenario: User locks an item from item detail
- **WHEN** an editor or owner toggles the item lock on in Web or Mobile and saves
- **THEN** `PATCH /api/v1/catalog/items/{item_id}` persists `is_locked = true` and displays the locked state on subsequent loads

#### Scenario: Read-only viewer cannot toggle item lock
- **WHEN** a `VIEWER` role user opens a locked or unlocked item
- **THEN** the lock state is visible as read-only and lock mutation requests are rejected with HTTP 403

### Requirement: Photo-level lock and reversible original backup
The system SHALL persist `is_locked`, `original_image`, `original_expires_at`, `cleanup_pipeline_version`, `cleaned_at`, and `cleanup_status` on `ItemPhoto`, provide photo lock and revert endpoints, and automatically lock a photo when a user manually rotates it, uploads with `auto_crop=false`, or reverts an automated cleanup.

#### Scenario: Manual photo rotation or revert auto-locks the photo
- **WHEN** an editor rotates a photo via the rotate endpoint or clicks **Revert to Original**
- **THEN** the system persists `ItemPhoto.is_locked = true` so scheduled image cleanup skips that photo

#### Scenario: Reverting an auto-cleaned photo restores the backup
- **WHEN** an editor triggers `POST /api/v1/catalog/items/{item_id}/photos/{photo_id}/revert` while an unexpired `original_image` exists
- **THEN** the system restores `original_image` as the active `image`, regenerates the thumbnail, clears the backup fields, marks `cleanup_status = "REVERTED"`, and sets `is_locked = true`

#### Scenario: Deleting a photo removes both active and backup files on commit
- **WHEN** an `ItemPhoto` with an active `image`, `thumbnail`, and `original_image` is deleted and the transaction commits
- **THEN** the `post_delete` cleanup deletes all three files from object storage

### Requirement: CollectionItem CharField length clamping
The catalog model SHALL clamp all non-choice `CharField` values to their configured `max_length` before persisting to the database so oversized AI-extracted or hydrated metadata cannot trigger `DataError` 500 responses.

#### Scenario: Paper bill with oversized Friedberg number and grade saves cleanly
- **WHEN** a user creates or updates a `PAPER` item with `friedberg_number`, `estimated_grade`, or `year` exceeding 32 characters
- **THEN** `CollectionItem.save()` truncates each non-choice `CharField` to `field.max_length` and persists the item with HTTP 201/200

### Requirement: Duplicate serial number detection
The catalog API and Scan & Add UI SHALL detect duplicate `serial_number` values within a workspace so users do not accidentally add the same serialized item twice.

#### Scenario: Duplicate paper bill serial number is rejected on save
- **WHEN** a user attempts to create or update a non-`CARD` item with a non-empty `serial_number` that already exists (case-insensitively) on another non-`CARD` item in the same workspace
- **THEN** the API responds with HTTP 409 Conflict identifying the existing item

#### Scenario: Different trading cards with matching parallel numbers are allowed
- **WHEN** a user adds two different `CARD` items with different titles and the same `serial_number` (e.g., `15/99`)
- **THEN** both items are created, while a duplicate `CARD` with the same `title` and `serial_number` is rejected with HTTP 409 Conflict

#### Scenario: Scan & Add displays live duplicate warning
- **WHEN** `cert_number` or `serial_number` on Scan & Add matches an existing item in the active workspace
- **THEN** Scan & Add renders a warning banner naming the existing item and linking to its detail page

### Requirement: Indexed static_ref_key canonical catalog linkage on CollectionItem
`CollectionItem` SHALL store `static_ref_key` (`CharField(120)`, default `""`) with a composite B-tree index on `(workspace, static_ref_key)` linking each identified item directly to its canonical `coin_master_catalog` (or equivalent asset-class) reference key.

#### Scenario: Re-hydration and filtering join directly by static_ref_key
- **WHEN** a user filters `GET /api/v1/catalog/items?static_ref_key=us_morgan_1921_d` or workspace re-hydration executes
- **THEN** the lookup resolves directly via the `(workspace, static_ref_key)` index

### Requirement: Indexed per-item attribution and PMD triage columns
`CollectionItem` SHALL store dedicated columns for `sheldon_number`, `coneca_number`, `attribution_status`, `error_classification`, and `pmd_type`, plus composite `(workspace, <field>)` B-tree indexes across all attribution columns (`fs_number`, `vam_number`, `overton_number`, `sheldon_number`, `coneca_number`, `breen_number`, `snow_number`, `error_classification`, `attribution_status`).

#### Scenario: Migration adds columns and indexes safely
- **WHEN** the schema migration runs against an existing database containing items
- **THEN** all existing rows receive safe defaults (`""`, `UNCHECKED`, `NONE`, `NONE`) and all composite attribution indexes exist on `CollectionItem`

### Requirement: Canonical normalization and SQL filtering/sorting of attribution codes
The catalog API SHALL normalize attribution codes on write (`ItemIn`, `ItemPatch`, variety patch endpoint) to canonical uppercase hyphenated formats (e.g., `FS-101`, `VAM-14`, `O-101`, `S-1`, `DDO-001`) and SHALL support exact/prefix SQL filtering, sorting, and free-text `q` search across all attribution columns in `list_items`.

#### Scenario: Filter and sort vault by FS and VAM numbers
- **WHEN** a user queries `GET /api/v1/catalog/items` with `fs_number=fs 101` or `has_attribution=true` or `error_classification=DIE_VARIETY` or `sort=fs_number`
- **THEN** the API normalizes the filter value, executes an indexed SQL query scoped to the workspace, and returns matching sorted items without scanning `attributes` JSON

#### Scenario: Attribution fields are editable via allowlist with provenance protection
- **WHEN** a user submits `sheldon_number`, `coneca_number`, `attribution_status`, `error_classification`, or `pmd_type` via `ItemIn` or `ItemPatch`
- **THEN** the API validates enum bounds, normalizes catalog codes, persists the fields, and marks their `specs_provenance` as `USER`

### Requirement: Denormalized indexed physical-authentication summary on CollectionItem
`CollectionItem` SHALL persist `physical_auth_status`, `last_verified_at`, `measured_weight_g`, `measured_diameter_mm`, `measured_thickness_mm`, `measured_sg`, `measured_ping_hz`, `magnetic_response`, `weight_tolerance_g`, `specific_gravity_target`, and `ping_frequency_hz_target` with composite indexes on `(workspace, physical_auth_status)`, `(workspace, last_verified_at)`, and `(workspace, magnetic_response)`. `list_items` SHALL read these columns directly without per-item `.exists()` queries.

#### Scenario: Vault list filters by verification status without N+1 queries
- **WHEN** a user requests `GET /api/v1/catalog/items?physical_auth_status=FAILED` or `sort=last_verified_at`
- **THEN** `list_items` uses the indexed column directly in SQL and executes zero per-item `PhysicalVerificationLog.exists()` queries

### Requirement: Indexed grading, strike, color, Details, CAC, and slab-generation columns
`CollectionItem` SHALL store `numeric_grade`, `photograde_user_grade`, `strike_designation`, `color_designation`, `is_details_grade`, `details_reason`, `surface_problems`, `cac_sticker`, `eye_appeal_tier`, and `slab_generation` with composite `(workspace, <field>)` B-tree indexes covering those fields plus `grade` and `estimated_grade`.

#### Scenario: Vault sorts numerically by grade instead of alphabetically
- **WHEN** a user requests `GET /api/v1/catalog/items?sort=-numeric_grade` on a vault containing `G-4`, `VF-20`, `AU-58`, `MS-63`, and `MS-65`
- **THEN** items return in exact Sheldon order: `MS-65`, `MS-63`, `AU-58`, `VF-20`, `G-4`

#### Scenario: Vault filters by strike designation or problem coin flag
- **WHEN** a user requests `GET /api/v1/catalog/items?strike_designation=FBL` or `is_details_grade=true` or `cac_sticker=GREEN`
- **THEN** `list_items` executes indexed SQL filters scoped to the workspace and returns matching items only

### Requirement: Indexed mintage, survival estimate, cert population, and transition columns
`CollectionItem` SHALL store `key_date_tier`, `survival_estimate_total`, `survival_estimate_ms65`, `cert_population`, `cert_population_higher`, and `transition_variant` with composite `(workspace, <field>)` indexes across those fields plus `mintage`, `is_key_date`, `(year, mint_mark)`, and `series`. `StaticNumismaticSpec` SHALL carry `survival_estimate_total`, `survival_estimate_ms65`, and `key_date_tier`.

#### Scenario: Vault sorts and filters by mintage and conditional rarity
- **WHEN** a user queries `GET /api/v1/catalog/items?key_date_tier=CONDITIONAL_RARITY&sort=survival_estimate_ms65`
- **THEN** `list_items` executes an indexed SQL query returning items ordered by ascending MS-65 survival count without reading `attributes` JSON

#### Scenario: Live cert population populates indexed columns only from authorized hydration
- **WHEN** an authoritative slab cert lookup returns `population` and `population_higher`
- **THEN** `CollectionItem.cert_population` and `CollectionItem.cert_population_higher` are updated directly while clean-room static survival estimates remain stored in `survival_estimate_total` and `survival_estimate_ms65`

### Requirement: Accurate transitional-year composition detection
`detect_transition_year_metal` and scan spot checks SHALL return `STEEL` (`2.70 g`, magnetic) for `1943` U.S. Lincoln Cents, flag `1942-P` Jefferson Nickels as `DUAL_COMPOSITION` requiring a large-`P`-above-Monticello visual check, flag `1982` cents (`3.11 g` copper vs. `2.50 g` zinc and Large vs. Small Date), flag `1965–1970` Kennedy Half Dollars (`40% silver`), and flag `1979-P` Susan B. Anthony Dollars for `WIDE_RIM` (Near Date) vs. `NARROW_RIM` inspection.

#### Scenario: 1943 Lincoln cent resolves as steel, not copper
- **WHEN** `detect_transition_year_metal("United States", "1 Cent", 1943)` runs
- **THEN** it returns `STEEL` (zinc-coated steel, `2.70 g`, magnetic) with a wrong-planchet alert for rare non-magnetic `3.11 g` copper

#### Scenario: 1942-P nickel triggers dual-composition check
- **WHEN** a `1942-P` Jefferson Nickel is evaluated
- **THEN** the system does NOT unconditionally assign 35% silver and instead prompts the user to verify whether a large `P` appears above Monticello

#### Scenario: 1979 SBA dollar triggers Wide vs Narrow Rim alert
- **WHEN** a `1979-P` Susan B. Anthony Dollar is scanned or matched
- **THEN** `spot_checks` includes a `WIDE_RIM` (Near Date) vs. `NARROW_RIM` check

### Requirement: Indexed per-item columns for Trading Cards
`CollectionItem` SHALL store dedicated typed columns (`card_game`, `set_name`, `set_code`, `card_number`, `card_rarity`, `card_finish`, `card_edition`, `card_language`, `raw_condition`) backfilled from `attributes` JSON, with workspace-scoped composite indexes on `(workspace, card_game, set_code, card_number)`, `(workspace, card_game, set_name)`, and `(workspace, card_rarity)`.

#### Scenario: Backfill preserves existing card JSON values in indexed columns
- **WHEN** the migration runs against items holding card fields in `attributes` JSON
- **THEN** all 9 card columns are populated deterministically without losing any `attributes` data, and `GET /api/v1/catalog/items?card_game=Pokemon&set_code=base1&card_number=4/102` executes via index

### Requirement: Indexed per-item columns for Banknotes, Goldbacks, and Bullion
`CollectionItem` SHALL store dedicated typed columns and workspace-scoped composite indexes for Banknotes/Goldbacks (`frb_district`, `series_year`, `treasurer_signature`, `secretary_signature`, `seal_color`, `is_star_note`, `star_note_rarity_tier`, `paper_quality_designation`, `goldback_state`, plus `friedberg_number`/`pick_number`) and Bullion (`refiner_id`, `refiner_accreditation`, `assay_serial`, `is_sealed_assay`, `bar_dimensions_mm`).

#### Scenario: Filter vault by Star Note rarity or LBMA bullion refiner
- **WHEN** a user queries `GET /api/v1/catalog/items?is_star_note=true&star_note_rarity_tier=RARE` or `?refiner_accreditation=LBMA_GD&is_sealed_assay=true`
- **THEN** `list_items` executes indexed SQL filters scoped to the workspace
