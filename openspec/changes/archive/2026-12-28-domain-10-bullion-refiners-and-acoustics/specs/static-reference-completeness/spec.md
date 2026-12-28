## ADDED Requirements

### Requirement: Comprehensive Bullion Refiner and Assay Dimension Registry
`data/corpus/bullion_refiners.csv` (mirrored to `backend/apps/catalog/reference_data/bullion_refiners.csv`) SHALL contain at least 450 rows covering LBMA active/former refiners, sovereign mints, vintage pours, and alternative metals with dimensions and security-feature metadata.

#### Scenario: Refiner lookup resolves dimensions and security metadata
- **WHEN** `lookup_refiner_stamp()` runs against major LBMA, sovereign, vintage pour, or Element metal bars
- **THEN** it returns canonical `refiner_id`, accreditation, standard purity, and `bar_dimensions_mm`
