# Spec Delta

## ADDED Requirements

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
