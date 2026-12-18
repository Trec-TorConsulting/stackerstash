# Spec Delta: Vision Identification

## ADDED Requirements

### Requirement: Double-pocket plastic 2x2 flip and collector shorthand parsing
The system SHALL distinguish cardboard 2x2 flips from plastic 2x2 flips during Vision/OCR intake, isolate adjacent paper insert tags in double-pocket flips from the coin subject, and parse standard collector shorthand (date/mint, grade, VAM/FS variety, cost) into structured notes/metadata.

#### Scenario: Separating paper insert tag in a double-pocket plastic flip
- **WHEN** a user photographs a coin inside a double-pocket plastic 2x2 flip alongside a handwritten paper insert in the second pocket
- **THEN** cropping centers on the coin rather than the paper tag, and OCR extracts the tag's grade/variety/price hints without misclassifying the paper tag as a banknote

#### Scenario: Detecting potential PVC flip from visual cues
- **WHEN** Vision identifies a soft, cloudy, or green-tinted vinyl 2x2 flip
- **THEN** it flags the holder material as `"PVC"` so the item receives a preservation alert after intake

### Requirement: Assay card, OGP clamshell, and Details slab recognition
The system SHALL recognize sealed assay cards (CertiPAMP, Valcambi, Perth CertiCard, RCM), US Mint OGP boxes/clamshells, and `Details`/`Genuine` slab labels without misreporting `Details` grades as straight numeric grades.

#### Scenario: Reading a PCGS or NGC Details slab label
- **WHEN** Vision/OCR reads a slab label containing `"UNC DETAILS"`, `"CLEANED"`, `"AU DETAILS"`, or `"GENUINE"`
- **THEN** `grade` preserves the `Details`/`Genuine` designation and sets `is_details_grade=True` rather than stripping it to a straight numeric grade
