# Spec Delta

## MODIFIED Requirements

### Requirement: Matcher returns prioritized spot checks
`match_static_reference` SHALL return a deduplicated, priority-ordered `spot_checks` list built from variety diagnostics, key dates/survival counts, transition-year metallurgy checks, counterfeit diagnostics, and banknote/storage notes, SHALL exclude hardcoded USD price-guide ranges (`estimated_raw_value_range_usd`) from static responses, SHALL include all curated `us_spot_` varieties even when invoked without a DB match, and SHALL match series names strictly on token boundaries so distinct series (such as `Buffalo Nickel` vs. `Gold Buffalo`) never cross-match.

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

## ADDED Requirements

### Requirement: Clean integer years and Overton/Sheldon starter coverage in varieties corpus
The compiled `varieties_errors` table SHALL store normalized integer `year` values (never Excel float strings such as `"1878.0"`), SHALL include starter clean-room rows for Overton (`O-*`) Capped Bust Half Dollars and Sheldon (`S-*`) Early Large Cents, and SHALL include every curated `us_spot_` variety row with structured `error_classification` and `pmd_type` hints.

#### Scenario: No float-formatted years or missing spotter rows
- **WHEN** the compiled `varieties_errors` dataset is validated
- **THEN** every populated `year` parses as a strict 4-digit integer, zero rows contain `estimated_raw_value_range_usd`, Overton and Sheldon attribution rows are present, and all 36 `us_spot_` varieties are present
