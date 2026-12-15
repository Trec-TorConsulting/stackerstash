# Spec Delta

## ADDED Requirements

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
