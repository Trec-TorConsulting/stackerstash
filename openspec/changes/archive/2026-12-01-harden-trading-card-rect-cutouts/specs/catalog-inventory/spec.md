## MODIFIED Requirements

### Requirement: Server Background Removal and Transparent Cutout Extraction
The server photo ingestion endpoint `/items/{item_id}/photos` SHALL support an optional `remove_background` parameter (defaulting to false) and `shape_hint` parameter, generating transparent PNG cutouts that completely eliminate background surfaces when requested by mobile or web clients.

#### Scenario: Photo uploaded with remove_background=true for circular coin
- **WHEN** a client uploads a coin photo with `remove_background=true` and `shape_hint=coin`
- **THEN** the image processing engine detects the circular coin contour, extracts an anti-aliased circular alpha mask via `extract_coin_cutout`, and saves the resulting image as a transparent PNG.

#### Scenario: Photo uploaded with remove_background=true for rectangular slab or banknote
- **WHEN** a client uploads a slab or note photo with `remove_background=true` and `shape_hint=rect` or `note`
- **THEN** the image processing engine detects the oriented outer rectangle, applies an anti-aliased rectangular alpha cutout via `extract_rectangular_cutout`, and saves the resulting image as a transparent PNG.

#### Scenario: Trading card clean cutout preserves full outer face
- **WHEN** a client uploads a trading card photo with `remove_background=true` and `shape_hint=rect` (including Pokémon/TCG cards with a strong inner rules-text or artwork panel)
- **THEN** the cutout frames the complete outer card border in approximately portrait trading-card aspect (~2.5∶3.5), and MUST NOT collapse onto nested inner panels (attack text boxes, artwork windows, or similar high-contrast insets)

## ADDED Requirements

### Requirement: Outer-boundary preference for rectangular card detection
When ranking rectangular candidates for `shape_hint=rect` or `slab`, the system SHALL prefer larger outer-card/slab candidates that match expected collectible aspect ranges over smaller high-edge-contrast inset rectangles, and SHALL discard inner-panel winners when a qualifying outer candidate exists.

#### Scenario: Strong inner text panel loses to outer card border
- **WHEN** a portrait trading card image contains both a full outer card contour and a smaller landscape inner text/rules panel with stronger internal edges
- **THEN** rectangular detection selects the outer card contour for cutout and the stored image retains name/artwork regions above the text panel

#### Scenario: Reject landscape inset when portrait outer candidate exists
- **WHEN** the highest raw edge-support score belongs to a landscape inset whose area is substantially smaller than a portrait outer rectangle candidate
- **THEN** the system rejects the inset and uses the outer portrait candidate for clean cutout
