# Spec Delta

## ADDED Requirements

### Requirement: Indexed mintage, survival estimate, cert population, and transition columns
`CollectionItem` SHALL store `key_date_tier`, `survival_estimate_total`, `survival_estimate_ms65`, `cert_population`, `cert_population_higher`, and `transition_variant` with composite `(workspace, <field>)` indexes across those fields plus `mintage`, `is_key_date`, `(year, mint_mark)`, and `series`. `StaticNumismaticSpec` SHALL carry `survival_estimate_total`, `survival_estimate_ms65`, and `key_date_tier`.

#### Scenario: Vault sorts and filters by mintage and conditional rarity
- **WHEN** a user queries `GET /api/v1/catalog/items?key_date_tier=CONDITIONAL_RARITY&sort=survival_estimate_ms65`
- **THEN** `list_items` executes an indexed SQL query returning items ordered by ascending MS-65 survival count without reading `attributes` JSON

#### Scenario: Live cert population populates indexed columns only from authorized hydration
- **WHEN** an authoritative slab cert lookup returns `population` and `population_higher`
- **THEN** `CollectionItem.cert_population` and `CollectionItem.cert_population_higher` are updated directly while clean-room static survival estimates remain stored in `survival_estimate_total` and `survival_estimate_ms65`

### Requirement: Accurate transitional-year composition detection
`detect_transition_year_metal` and scan spot checks SHALL return `STEEL` (`2.70 g`, magnetic) for `1943` U.S. Lincoln Cents, flag `1942-P` Jefferson Nickels as `DUAL_COMPOSITION` requiring a large-`P`-above-Monticello visual check, flag `1982` cents (`3.11 g` copper vs. `2.50 g` zinc and Large vs. Small Date), flag `1965–1970` Kennedy Half Dollars (`40% silver`), and flag `1979-P` Susan B. Anthony Dollars for `WIDE_RIM` (Near Date) vs. `NARROW_RIM` inspection.

#### Scenario: 1943 Lincoln cent resolves as steel, not copper
- **WHEN** `detect_transition_year_metal("United States", "1 Cent", 1943)` runs
- **THEN** it returns `STEEL` (zinc-coated steel, `2.70 g`, magnetic) with a wrong-planchet alert for rare non-magnetic `3.11 g` copper

#### Scenario: 1942-P nickel triggers dual-composition check
- **WHEN** a `1942-P` Jefferson Nickel is evaluated
- **THEN** the system does NOT unconditionally assign 35% silver and instead prompts the user to verify whether a large `P` appears above Monticello

#### Scenario: 1979 SBA dollar triggers Wide vs Narrow Rim alert
- **WHEN** a `1979-P` Susan B. Anthony Dollar is scanned or matched
- **THEN** `spot_checks` includes a `WIDE_RIM` (Near Date) vs. `NARROW_RIM` check
