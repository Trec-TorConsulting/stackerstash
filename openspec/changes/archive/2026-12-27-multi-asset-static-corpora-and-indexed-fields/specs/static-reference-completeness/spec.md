# Spec Delta

## ADDED Requirements

### Requirement: LBMA Good Delivery and sovereign bullion refiner registry
The static corpus SHALL include a normalized bullion refiner registry covering LBMA Good Delivery refiners (`PAMP Suisse`, `Valcambi`, `Perth Mint`, `Argor-Heraeus`, `Metalor`), sovereign mints, and major boutique refiners (`Engelhard`, `Johnson Matthey`, `Geiger`, `Sunshine Minting`) with standard bar dimensions, assay card dimensions, purities (`995.0`–`999.9`), and accreditation tier for offline OCR normalization.

#### Scenario: Refiner alias normalizes OCR bar stamp locally
- **WHEN** OCR reads `"PAMP SUISSE 100g 999.9 FINE GOLD"`
- **THEN** local lookup resolves `refiner_id = pamp_suisse`, `refiner_accreditation = LBMA_GD`, standard purity `0.9999`, and assay card dimensions
