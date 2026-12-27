# Spec Delta

## ADDED Requirements

### Requirement: Native Mobile expo-sqlite corpus and on-device OCR/barcode scanning
Native Mobile (iOS/Android) SHALL store the relational static corpus locally in `expo-sqlite` (initial `.sqlite.gz` download + transactional delta patches) and SHALL run native on-device OCR (**Apple Vision** on iOS, **Google ML Kit** on Android) plus native barcode scanning against the local SQLite database for sub-10ms offline coin-show identification.

#### Scenario: Mobile resolves coin offline at a coin show
- **WHEN** a collector scans a `1921-D Morgan Dollar` in airplane mode on iOS or Android
- **THEN** on-device OCR extracts text, `expo-sqlite` resolves the canonical coin record, physical tolerances, varieties, and spot checks in under 10 ms, and returns `gate_decision = LOCAL_PASS` with zero network requests
