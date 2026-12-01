## MODIFIED Requirements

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

### Requirement: Server Background Removal and Transparent Cutout Extraction
The server photo ingestion endpoint `/items/{item_id}/photos` SHALL support an optional `remove_background` parameter (defaulting to false) and `shape_hint` parameter, generating transparent PNG cutouts that completely eliminate background surfaces when requested by mobile or web clients, with each cutout rotated to content-upright orientation when confidence is sufficient.

#### Scenario: Photo uploaded with remove_background=true for circular coin
- **WHEN** a client uploads a coin photo with `remove_background=true` and `shape_hint=coin`
- **THEN** the image processing engine detects the circular coin contour, extracts an anti-aliased circular alpha mask via `extract_coin_cutout`, orients the coin content upright, and saves the resulting image as a transparent PNG

#### Scenario: Photo uploaded with remove_background=true for rectangular slab or banknote
- **WHEN** a client uploads a slab or note photo with `remove_background=true` and `shape_hint=rect` or `note`
- **THEN** the image processing engine detects the oriented rectangle, applies an anti-aliased rectangular alpha cutout via `extract_rectangular_cutout`, orients content upright, and saves the resulting image as a transparent PNG

#### Scenario: Trading card clean cutout oriented with top edge up
- **WHEN** a trading card photo is processed with clean cutout / `shape_hint=rect`
- **THEN** the stored card face is rotated so the card’s top (name/header edge) is up, whether the phone captured it sideways or upside-down

## ADDED Requirements

### Requirement: Content-upright orientation for Obverse and Reverse faces
Independently for each uploaded face (Obverse/Front and Reverse/Back), after subject isolation (clean cutout or auto-crop), the system SHALL choose a 0/90/180/270° rotation that makes legends and primary design elements reading-upright for the item type. Manual user rotation after processing SHALL remain available and authoritative for that photo.

#### Scenario: Reverse oriented independently of Obverse
- **WHEN** Obverse is captured upright but Reverse is photographed rotated relative to the camera
- **THEN** Reverse is auto-rotated to its own upright orientation without forcing Obverse to change

#### Scenario: Low-confidence orientation leaves image unchanged
- **WHEN** orientation cues are too weak to choose among 90° multiples with adequate confidence
- **THEN** the system leaves the processed framing unrotated (aside from EXIF normalization already applied) rather than guessing randomly, and the user can still manually rotate
