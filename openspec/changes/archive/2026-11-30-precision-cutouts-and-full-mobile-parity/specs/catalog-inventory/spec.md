## MODIFIED Requirements

### Requirement: Multi-photo attachment and gallery view
The system SHALL allow each item to store multiple labeled photos (e.g., Obverse/Front, Reverse/Back, Slab Label, Assay/Receipt) and display a primary thumbnail in a visual gallery with precision background removal.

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
