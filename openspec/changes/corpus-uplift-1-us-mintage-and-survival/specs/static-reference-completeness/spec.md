# Spec Delta

## ADDED Requirements

### Requirement: Expanded U.S. date/mint mintage and survival catalog synced to Postgres
The static corpus SHALL include at least 900 U.S. Mint date/mint rows in `coin_master_catalog.csv` with `original_mintage`, `survival_estimate_total`, `survival_estimate_ms`, and `key_date_tier` (covering classic through 2026 Semiquincentennial releases), and `seed_static_reference_catalog()` SHALL sync those values onto `StaticNumismaticSpec`.

#### Scenario: Seeding populates mintage and survival counts on StaticNumismaticSpec
- **WHEN** `seed_static_reference_catalog()` runs
- **THEN** matching U.S. `StaticNumismaticSpec` records receive non-null `mintage` and `survival_estimate_total` values from `coin_master_catalog.csv`

#### Scenario: Vault enrichment resolves survival counts even without static_ref_key
- **WHEN** `enrich_item_from_new_corpus_fields()` runs on a `1921-D Morgan Dollar` without `static_ref_key`
- **THEN** the item receives `mintage`, `survival_estimate_total`, and `key_date_tier` from the compiled `coin_master_catalog.json` index
