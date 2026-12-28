# Spec Delta

## ADDED Requirements

### Requirement: Expanded bullion refiner registry and dynamic CSV matching
`data/corpus/bullion_refiners.csv` SHALL contain at least 200 refiner and bar-size rows with `dimensions_mm`, `purity`, and `ocr_keywords` (including Geiger Edelmetalle squares, Valcambi CombiBars, Element Bars CP Grade 1 Titanium 1kg, Mount Everest Mint, and fractional gold assay cards), and `lookup_refiner_stamp()` SHALL match dynamically across all CSV rows.

#### Scenario: Dynamic lookup resolves Titanium 1kg bar and Geiger 50g dimensions
- **WHEN** `lookup_refiner_stamp("1000g Titanium Bar, Cp Grade 1")` or `lookup_refiner_stamp("Geiger Edelmetalle 50g Silver Bar")` is called
- **THEN** it returns the matching `refiner_id`, `canonical_name`, `refiner_accreditation`, and non-empty `bar_dimensions_mm`
