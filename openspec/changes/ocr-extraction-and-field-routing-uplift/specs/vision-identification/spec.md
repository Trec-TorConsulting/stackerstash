# Spec Delta

## ADDED Requirements

### Requirement: Adaptive multi-pass ROI and CLAHE OCR preprocessing
The system SHALL run a conditional high-resolution slab-label crop whenever slab cues appear, a bilateral-filtered CLAHE pass for stamped metallic serials (such as Geiger silver bar backs), and targeted ROI passes for banknote/COA/card text within the bounded OCR time budget.

#### Scenario: Geiger silver bar back serial extracted via CLAHE pass
- **WHEN** front or back photos indicate a Geiger or bullion assay bar and standard OCR misses the stamped serial
- **THEN** the OCR pipeline applies bilateral denoising and CLAHE contrast enhancement across uploaded faces and extracts the stamped serial number into `serial_number`

#### Scenario: Slab label re-read at high resolution even when year is present
- **WHEN** full-frame OCR detects a grading service (`PCGS`, `NGC`, `PMG`, `ANACS`, `ICG`, `CACG`, `PSA`, `BGS`, `CGC`, `SGC`, `TAG`)
- **THEN** the pipeline still executes the high-resolution label crop within the remaining OCR deadline to capture mint marks, designations, varieties, and `Details` reasons

### Requirement: Slab grade, surface modifier, variety, and error label parsing
The system SHALL parse printed/handwritten slab and 2x2 flip labels into `mint_mark`, `strike_designation` (`FS`, `FB`, `FSB`, `FBL`, `FH`, `PL`, `DMPL`, `DPL`, `CAM`, `DCAM`, `UCAM`), `color_designation` (`RD`, `RB`, `BN`), `is_details_grade`, `details_reason`, `surface_problems`, `variety`, and `error_type`.

#### Scenario: Details slab with strike and problem reason parsed
- **WHEN** OCR reads `"1921-D MORGAN $1 UNC DETAILS CLEANED"` on a slab label
- **THEN** the candidate sets `mint_mark="D"`, `is_details_grade=true`, `details_reason="CLEANED"`, and `surface_problems=["CLEANED"]`

#### Scenario: Mint error and die variety parsed from label
- **WHEN** OCR reads `"VAM-14"` or `"OFF-CENTER 15% MINT ERROR"` on a slab or 2x2 flip
- **THEN** the candidate populates `variety` or `error_type` accordingly

### Requirement: Expanded paper banknote, COA, mintage, and trading card OCR parsing
The system SHALL parse world and US banknote serials, star notes, `friedberg_number`, and `pick_number`; parse COA/packaging `mintage` and numbered edition ratios (`X/Y`); and parse alphanumeric trading card numbers, `set_code`, `card_edition`, and `rarity`.

#### Scenario: COA mintage and numbered copy extracted
- **WHEN** OCR reads `"Certificate of Authenticity ... Mintage: 2,500 ... #142/2500"`
- **THEN** the candidate sets `mintage=2500` and `serial_number="142/2500"` without treating it as a trading card number

#### Scenario: PMG banknote label populates Friedberg and Pick numbers
- **WHEN** OCR reads `"Fr. 1900-B"` or `"Pick# 123a"` on a banknote slab
- **THEN** the candidate populates `friedberg_number` or `pick_number` alongside `serial_number`

### Requirement: Complete OCR-to-candidate and scan-form field routing
The system SHALL preserve all OCR-extracted fields through `_merge_ocr_hints_into_parsed()`, `merge_identify_faces()`, and `ScanAddPage` form hydration, filling empty fields without overwriting `USER`-locked edits.

#### Scenario: All extracted OCR fields populate scan review form
- **WHEN** local OCR or combined identification returns `mint_mark`, `strike_designation`, `color_designation`, `details_reason`, `surface_problems`, `variety`, `error_type`, `mintage`, `friedberg_number`, `pick_number`, `cac_sticker`, or `slab_stickers`
- **THEN** `ScanAddPage` maps every returned field into the editable scan form state
