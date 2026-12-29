# Spec Delta

## ADDED Requirements

### Requirement: Reviewed varieties corpus with integer years
The compiled varieties table SHALL store populated years as strict four-digit integers, SHALL omit static price ranges, and SHALL publish only reviewed variety rows, each with a structured error classification.

#### Scenario: Validated varieties
- **WHEN** the compiled varieties dataset is validated
- **THEN** every populated year is a four-digit integer, no row has a price range, and every published spotter row has a citation and an error classification

## MODIFIED Requirements

### Requirement: Matcher returns prioritized spot checks
`match_static_reference` SHALL return a deduplicated, priority-ordered `spot_checks` list from variety, key-date/survival, transition-year, counterfeit, and banknote notes, SHALL omit hardcoded USD price ranges (`estimated_raw_value_range_usd`), SHALL include all reviewed `us_spot_` varieties without a DB match, and SHALL match series strictly on token boundaries (e.g., `Buffalo Nickel` vs. `Gold Buffalo`).

#### Scenario: 1944 cent gets magnet and weight check
- **WHEN** a 1944 Lincoln cent is matched
- **THEN** `spot_checks` includes a check mentioning the magnet test and 2.7 g steel versus 3.11 g copper

#### Scenario: 1982 cent and 1943 war nickel get transition checks
- **WHEN** a 1982 Lincoln cent or 1943 Jefferson war nickel is matched
- **THEN** the cent includes 3.11 g copper vs 2.5 g zinc and small/large date, and the nickel includes the large mint mark above Monticello and 35% silver

#### Scenario: No static USD price range leaks into spot checks
- **WHEN** `match_static_reference` or Vision enrichment attaches `spot_checks` for a Cherrypicker or VAM variety
- **THEN** `spot_checks` contains `rarity_tier` and diagnostic checkpoints only and omits `estimated_raw_value_range_usd`

#### Scenario: Gold Buffalo does not trigger Buffalo Nickel diagnostics
- **WHEN** a `2024 American Gold Buffalo` is matched
- **THEN** `spot_checks` does NOT contain `1937-D Three-Legged Buffalo Nickel` or nickel variety diagnostics

#### Scenario: Vision-only enrichment still surfaces all curated spotter varieties
- **WHEN** `attach_spot_checks_to_candidate` runs with `specs=None` for a `1969-S Lincoln Cent` or `1982-D Small Date Copper Cent` or `2004-D Wisconsin Quarter`
- **THEN** the matching curated variety diagnostic is returned from the compiled `varieties_errors` table

#### Scenario: Unknown coin returns empty spot checks
- **WHEN** no static reference match exists
- **THEN** `spot_checks` is empty and no error is raised

## REMOVED Requirements

### Requirement: Clean integer years and Overton/Sheldon starter coverage in varieties corpus
**Reason**: It requires all 36 `us_spot_` rows whether or not they were reviewed.

**Migration**: Replaced by "Reviewed varieties corpus with integer years".
