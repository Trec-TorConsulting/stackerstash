# Spec Delta

## ADDED Requirements

### Requirement: Single serial analyzer, BEP Star Note rarity lookup, and signature matrix
The system SHALL consolidate `grading/banknote.py` onto `reference_data/banknote_guru.py`, SHALL query `StaticBanknoteSpec(record_kind="STAR_RUN")` by `(series, denomination, frb_district, serial_range_start..end)` to assign BEP print-run Star Note rarity tiers (`COMMON` | `SEMI_SCARCE` | `SCARCE` | `RARE`), and SHALL validate US FRN `(series_year, treasurer_signature, secretary_signature)` pairs against public-domain BEP records.

#### Scenario: Star Note serial resolves actual BEP run rarity
- **WHEN** `analyze_us_serial()` evaluates a Star Note matching a `<= 640,000` print run in `StaticBanknoteSpec`
- **THEN** it returns `is_star_note = true`, `star_note_rarity_tier = RARE`, and the matching print run size instead of a flat hardcoded `"SCARCE"` label

#### Scenario: Invalid FRN signature pairing triggers mismatch warning
- **WHEN** a user submits a `2017A` FRN with an incompatible Treasurer/Secretary signature pair
- **THEN** the validator flags the signature mismatch for authentication review

### Requirement: Unified 12-state Goldback registry and exact fractional math
All backend, Web, and Mobile modules SHALL share `goldback.py`'s canonical state list and exact fine-gold weights (`1/4 = 0.00025`, `1/2 = 0.0005`, `1 = 0.001`, `2 = 0.002`, `5 = 0.005`, `10 = 0.01`, `25 = 0.025`, `50 = 0.05`, `100 = 0.1` ozt), and both Web and Mobile SHALL provide an interactive Goldback denomination picker, FRB `A1`–`L12` decoder, and banknote edit controls.

#### Scenario: 1/2 Goldback resolves to 0.0005 ozt everywhere
- **WHEN** a `1/2 Goldback` is parsed, saved, or compiled across backend, Web, or Mobile
- **THEN** its fine gold weight is exactly `0.0005 ozt` (`1/2000 ozt`, `0.01555 g`) and `1 Goldback` is `0.001 ozt` (`1/1000 ozt`)
