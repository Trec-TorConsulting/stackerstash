# Spec Delta

## ADDED Requirements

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
