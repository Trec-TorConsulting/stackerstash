## ADDED Requirements

### Requirement: Collection packs appear in coverage status
Operator reference coverage status SHALL include a `collection_packs` domain with pack count, slot count, completeness tier, and min-row gate so demo-only sample packs cannot mark the domain complete.

#### Scenario: Coverage lists collection packs
- **WHEN** an authenticated operator requests reference coverage status after CORE pack seed
- **THEN** the response includes `collection_packs` with counts and `complete` based on configured thresholds

### Requirement: Raised CORE coverage floors after guru load
After guru corpus load, CORE domains for `us_coins`, `bullion`, and `cards` SHALL use min_row thresholds that exceed prior demo-era floors so incomplete installs remain marked incomplete.

#### Scenario: Demo-only DB still incomplete
- **WHEN** only legacy root demo fixtures are loaded
- **THEN** coverage status reports incomplete for us_coins and/or collection_packs
