# Spec Delta

## MODIFIED Requirements

### Requirement: Unified canonical set-template loader with slot tiers
`CollectionPack` and `RegistryTemplate` SHALL be seeded from a single canonical set-template source with no duplicate or conflicting definitions, `CollectionPackSlot` SHALL store `slot_tier` (`KEY_DATE` | `SEMI_KEY` | `COMMON` | `VARIETY`), all repaired collector set definitions (including `2000-P` Cheerios Dollar) SHALL load without column-shifted metadata, and Goldback completeness packs SHALL use official denominations (`1/4`, `1/2`, `1`, `2`, `3`, `5`, `10`, `25`, `50`, `100`, and any later official denomination) — never `20`.

#### Scenario: Goldback completeness pack uses 25 instead of 20
- **WHEN** the Goldback collection pack is generated or seeded
- **THEN** its denomination slots include `25` and do NOT include `20`

#### Scenario: Collector set metadata is uncorrupted
- **WHEN** `SET-BUL-LUNAR`, `SET-BUL-GEIGER-SQ`, `SET-BUL-VALCAMBI`, `SET-CUR-SIL-CERT`, `SET-CUR-USN-RED`, `SET-CUR-GB-STATE`, `SET-WLD-CAN-1967`, and `SET-TCG-PKM-BASE` are loaded
- **THEN** every row has valid `years_covered`, numeric `total_slots`, and accurate `key_slots`, and Sacagawea Cheerios lists `2000-P` (not `2000-W`)
