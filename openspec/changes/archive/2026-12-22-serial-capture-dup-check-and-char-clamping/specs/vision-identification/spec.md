## ADDED Requirements

### Requirement: Universal serial number extraction across item categories
Vision identification and local OCR SHALL transcribe any clearly legible serial number, control number, or numbered edition on paper currency, bullion bars, coins, rounds, medals, CoA/assay cards, trading cards, and slabs into `serial_number` (separate from `cert_number`).

#### Scenario: Labeled serial number on a bar or CoA is extracted by local OCR
- **WHEN** local OCR reads a labeled serial number (`SERIAL`, `SERIAL NO`, `S/N`, `SN`) on a non-banknote item
- **THEN** `serial_number` is populated without misclassifying the item as `PAPER`
