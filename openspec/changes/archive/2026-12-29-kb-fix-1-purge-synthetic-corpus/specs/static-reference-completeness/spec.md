# Spec Delta

## ADDED Requirements

### Requirement: Compiled corpus syncs into serving stores
Seeding SHALL load every published corpus dataset that the server serves from its database, SHALL remove corpus-owned records no longer published, SHALL invalidate match caches, and SHALL NOT store static prices.

#### Scenario: Seed
- **WHEN** seeding runs after a corpus build
- **THEN** every published record of those datasets is present and match caches are invalidated

## REMOVED Requirements

### Requirement: Full Compiled Corpus Sync Into Postgres
**Reason**: It only upserts and is tied to the expanded datasets.

**Migration**: Replaced by "Compiled corpus syncs into serving stores".

### Requirement: Expanded U.S. date/mint mintage and survival catalog synced to Postgres
**Reason**: Its 900-row floor and mandatory survival estimates were met with generated data.

**Migration**: Seeding still syncs available mintage. Coverage returns through `kb-content-us-coins-core`.

### Requirement: Expanded world and ancient coinage taxonomy
**Reason**: It mandates a nonexistent 1.5 oz silver Philharmonic and a 120-row floor.

**Migration**: Retained world rows stay in the corpus. Coverage returns through `kb-content-world-coins-core`.

### Requirement: Expanded bullion refiner registry and dynamic CSV matching
**Reason**: Its 200-row floor and mandatory dimensions were met with generated sizes.

**Migration**: Refiner lookup continues over retained rows. See `kb-content-bullion-expansion`.

### Requirement: Comprehensive U.S. Coinage Date and Survival Matrix
**Reason**: Its 2,600-row floor was met with formula mintages.

**Migration**: See `kb-content-us-coins-core`.

### Requirement: Comprehensive Bullion Refiner and Assay Dimension Registry
**Reason**: Its 450-row floor was met with size matrices.

**Migration**: See `kb-content-bullion-expansion`.

### Requirement: Expanded World and Ancient Taxonomy Corpus
**Reason**: Its 400-row floor was met with templated clones.

**Migration**: See `kb-content-world-coins-core`.
