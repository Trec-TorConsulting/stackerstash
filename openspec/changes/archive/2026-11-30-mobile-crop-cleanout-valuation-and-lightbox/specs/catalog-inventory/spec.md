# Spec Delta: catalog-inventory

## ADDED Requirements

### Requirement: Server Background Removal and Transparent Cutout Extraction
The server photo ingestion endpoint `/items/{item_id}/photos` SHALL support an optional `remove_background` parameter (defaulting to false) and `shape_hint` parameter, generating transparent PNG cutouts that completely eliminate background surfaces when requested by mobile or web clients.

#### Scenario: Photo uploaded with remove_background=true for circular coin
- **WHEN** a client uploads a coin photo with `remove_background=true` and `shape_hint=coin`
- **THEN** the image processing engine detects the circular coin contour, extracts an anti-aliased circular alpha mask via `extract_coin_cutout`, and saves the resulting image as a transparent PNG.

#### Scenario: Photo uploaded with remove_background=true for rectangular slab or banknote
- **WHEN** a client uploads a slab or note photo with `remove_background=true` and `shape_hint=rect` or `note`
- **THEN** the image processing engine detects the oriented rectangle, applies an anti-aliased rectangular alpha cutout via `extract_rectangular_cutout`, and saves the resulting image as a transparent PNG.
