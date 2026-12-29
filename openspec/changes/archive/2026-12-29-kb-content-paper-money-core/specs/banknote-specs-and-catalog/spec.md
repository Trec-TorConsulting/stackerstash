# Spec Delta

## MODIFIED Requirements

### Requirement: Unified 12-state Goldback registry and exact fractional math
All backend, Web, and Mobile modules SHALL share `goldback.py`'s canonical state list and exact fine-gold weights (`1/4 = 0.00025`, `1/2 = 0.0005`, `1 = 0.001`, `2 = 0.002`, `3 = 0.003`, `5 = 0.005`, `10 = 0.01`, `25 = 0.025`, `50 = 0.05`, `100 = 0.1` ozt, plus any later official denomination in the registry), and both Web and Mobile SHALL provide an interactive Goldback denomination picker, FRB `A1`–`L12` decoder, and banknote edit controls.

#### Scenario: 1/2 Goldback resolves to 0.0005 ozt everywhere
- **WHEN** a `1/2 Goldback` is parsed, saved, or compiled across backend, Web, or Mobile
- **THEN** its fine gold weight is exactly `0.0005 ozt` (`1/2000 ozt`, `0.01555 g`) and `1 Goldback` is `0.001 ozt` (`1/1000 ozt`)
