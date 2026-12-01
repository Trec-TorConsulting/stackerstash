# Spec Delta

## ADDED Requirements

### Requirement: Automated fancy serial and star note OCR detection
During Vision AI or RapidOCR banknote intake, the system SHALL parse extracted serial numbers through a deterministic classifier to auto-tag `STAR_NOTE`, `RADAR`, `REPEATER`, `SOLID`, `BINARY`, `LADDER`, and `LOW_SERIAL` (`< 1000`), and expose dedicated `pick_number` and `friedberg_number` fields.

#### Scenario: Vision scan detects a Radar Star Note
- **WHEN** a user scans a `$1` Federal Reserve Note and OCR extracts serial `B12344321*`
- **THEN** the intake prefill automatically sets `serial_number = "B12344321*"` and attaches `STAR_NOTE` and `RADAR` fancy-serial badges
