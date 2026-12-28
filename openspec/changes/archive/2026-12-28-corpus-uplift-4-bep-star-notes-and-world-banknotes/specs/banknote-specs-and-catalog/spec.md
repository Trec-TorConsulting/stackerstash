# Spec Delta

## ADDED Requirements

### Requirement: Comprehensive BEP Star Note print-run matrix and expanded banknote rules
`us_star_runs.json` SHALL contain at least 250 public BEP Star Note records covering 1928–2024 U.S. Silver Certificates (including `1957-B`) and Federal Reserve Notes, `banknote_rules.csv` SHALL contain at least 75 rows including major world banknotes, and `lookup_star_note_run()` SHALL normalize series-year hyphens and denomination symbols.

#### Scenario: 1957-B Silver Certificate Star Note resolves print-run rarity tier
- **WHEN** `lookup_star_note_run("1957-B", "$1", "", 123456)` is called against seeded `StaticBanknoteSpec`
- **THEN** it returns the matching print run size and `star_note_rarity_tier`
