# Spec Delta

## ADDED Requirements

### Requirement: Indexed static_ref_key canonical catalog linkage on CollectionItem
`CollectionItem` SHALL store `static_ref_key` (`CharField(120)`, default `""`) with a composite B-tree index on `(workspace, static_ref_key)` linking each identified item directly to its canonical `coin_master_catalog` (or equivalent asset-class) reference key.

#### Scenario: Re-hydration and filtering join directly by static_ref_key
- **WHEN** a user filters `GET /api/v1/catalog/items?static_ref_key=us_morgan_1921_d` or workspace re-hydration executes
- **THEN** the lookup resolves directly via the `(workspace, static_ref_key)` index
