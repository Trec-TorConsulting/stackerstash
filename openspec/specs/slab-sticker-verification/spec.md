# slab-sticker-verification Specification

## Purpose
Defines the reference taxonomy, OCR and computer-vision detection, market-impact metadata, and marketplace comp-search integration for secondary slab verification and eye-appeal stickers across coins, banknotes, and trading cards.

## Requirements

### Requirement: Secondary slab sticker reference taxonomy
The system SHALL maintain a curated static reference dataset covering secondary slab stickers (`CAC` Green/Gold, `CMQ` / `CMQ-X`, `Eagle Eye Photo Seal`, `QA Check` Standard/Gold, `MAC`, `MBA` Silver/Gold/Black Diamond, `PWCC` / `Fanatics Collect` Eye Appeal, `Fanatics Authentic`, and `Goldin` seals) with market-impact tier, eligible grading services, and collector guidance.

#### Scenario: Knowledge base and UI resolve sticker meaning
- **WHEN** a user or appraisal workflow inspects a detected sticker such as `Eagle Eye Photo Seal` or `CMQ-X`
- **THEN** the system returns its canonical service name, tier, eligible asset classes, and market-value impact explanation from the static reference dataset

### Requirement: Multi-sticker persistence with CAC backward compatibility
The system SHALL persist detected or user-selected secondary stickers in `Item.slab_stickers` as a normalized list of `{service, tier, source, confidence}` entries while keeping `Item.cac_sticker` (`NONE`, `GREEN`, `GOLD`) synchronized for existing filters and indexes.

#### Scenario: Dual stickers on a single slab are preserved
- **WHEN** a Flying Eagle Cent slab carries both a `CAC` Green Bean and an `Eagle Eye Photo Seal`
- **THEN** `Item.slab_stickers` stores both entries and `Item.cac_sticker` is set to `GREEN`

### Requirement: OCR and visual sticker detection on slab fronts
The system SHALL detect secondary slab stickers during intake via OCR text cues and bounded OpenCV color/contour heuristics on the slab border outside the central coin/card region, never overwriting user-locked sticker selections.

#### Scenario: CAC or QA sticker detected from slab front
- **WHEN** an uploaded slab front image contains a recognized sticker text token or a matching border sticker region
- **THEN** the identification candidate includes the detected `slab_stickers` entry (and `cac_sticker` when `CAC`) with its detection source and confidence

### Requirement: Sticker-aware marketplace comp search enrichment
The system SHALL include high-impact secondary sticker qualifiers (such as `CAC`, `CAC Gold`, `CMQ`, `Eagle Eye`, `QA`, `MBA`) in marketplace comp and appraisal search queries when present on the item.

#### Scenario: CAC Gold Bean coin searches stickered comps
- **WHEN** an appraisal or comp search runs for a graded coin with `cac_sticker="GOLD"`
- **THEN** the generated comp query includes the `CAC Gold` qualifier so returned comps reflect stickered market premiums
