# Spec Delta

## ADDED Requirements

### Requirement: Expanded attribution catalog and die marker overlays
`data/corpus/varieties_and_errors.csv` SHALL contain at least 400 clean-room attribution rows spanning VAM (Morgan/Peace), Overton, Sheldon, FS Cherrypickers', and Error-Ref categories, and `data/corpus/die_marker_overlays.json` SHALL contain at least 30 key-date/variety overlay entries.

#### Scenario: Expanded varieties compile with valid catalog indices
- **WHEN** `compile_static_corpus.py` runs
- **THEN** `varieties_and_errors` contains at least 400 rows including expanded VAM, Overton, Sheldon, and FS codes with zero static USD prices
