# Spec Delta

## ADDED Requirements

### Requirement: Complete 13-grader slab and barcode rules without blind fallbacks
`slab_and_barcode_rules` and `parse_slab_barcode()` (shared across backend, Web, and Mobile) SHALL document and parse rules for all 13 services (`PCGS`, `NGC`, `CACG`, `ANACS` including 6-digit certs, `ICG`, `PMG`, `PCGS_BANKNOTE`, `PSA`, `BGS`, `CGC`, `SGC`, `TAG`, `CAC`) and SHALL return `grading_service = null` plus `candidate_services` when a barcode format is ambiguous rather than defaulting blindly to `PSA` or `NGC`.

#### Scenario: Plain 8-digit barcode returns disambiguation candidates instead of PSA
- **WHEN** `parse_slab_barcode("41234567")` is called without label OCR text or URL context
- **THEN** it returns `grading_service = null`, `barcode_format = "NUMERIC_AMBIGUOUS"`, and `candidate_services` listing eligible graders (`PCGS`, `PSA`, `CGC`, `SGC`, `BGS`, etc.)

#### Scenario: Hyphenated NGC/PMG barcode disambiguates cleanly
- **WHEN** `parse_slab_barcode("1234567-001")` is called without category/OCR context
- **THEN** it returns `candidate_services = ["NGC", "PMG"]` instead of forcing `"NGC"`
