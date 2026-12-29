# Spec Delta

## MODIFIED Requirements

### Requirement: Completeness tiers for factual reference coverage
The system SHALL maintain a published completeness model for local reference data with at least three tiers—`CORE` (required for every covered category to ship), `EXTENDED` (major varieties, star runs, vintage hallmarks, ancient norms), and `INDEX` (set/franchise indexes and lookup stubs)—and SHALL report per-domain coverage counts and last sync provenance for operators.

#### Scenario: Operator views reference coverage status
- **WHEN** an authenticated operator requests reference sync/coverage status
- **THEN** the response includes per-domain record counts (US coins by series, varieties, banknotes, Goldbacks, bullion, cards), completeness tier for each domain, `last_synced_at`, and `source_name` without exposing third-party API secrets

#### Scenario: CORE tier is insufficient when only demo seeds exist
- **WHEN** a domain’s local corpus contains only demo/seed rows that do not satisfy the domain's required coverage checklist
- **THEN** coverage status marks that domain as incomplete and weekly/static sync continues to treat the domain as needing corpus expansion

### Requirement: Licensed-safe and attributable public sources
The system SHALL prefer public-domain, government, mint-published, and explicitly licensed or terms-compliant open datasets for bulk factual rows, record `source_name` and a citation to the originating publisher on every static record, and SHALL NOT scrape copyrighted guidebook prose or proprietary price tables into the corpus.

#### Scenario: Each static row carries provenance
- **WHEN** a static numismatic, banknote, or card reference row is upserted
- **THEN** it stores a non-empty `source_name` and a citation identifying the originating publisher or permitted public feed

#### Scenario: Copyrighted guidebook text is not ingested
- **WHEN** a sync or seed job is configured for the factual corpus
- **THEN** it does not ingest copyrighted Red Book / Cherrypickers narrative prose or proprietary price columns as corpus content

### Requirement: Collection packs appear in coverage status
Operator reference coverage status SHALL include a `collection_packs` domain with pack count, slot count, completeness tier, and checklist results so demo-only sample packs cannot mark the domain complete.

#### Scenario: Coverage lists collection packs
- **WHEN** an authenticated operator requests reference coverage status after CORE pack seed
- **THEN** the response includes `collection_packs` with counts and `complete` based on the domain's required checklist

## REMOVED Requirements

### Requirement: Raised CORE coverage floors after guru load
**Reason**: Row floors reward volume over accuracy.

**Migration**: Required checklists in `corpus-coverage-assurance` keep demo-only installs incomplete.

### Requirement: Coverage thresholds for expanded US Mint, fractional, and world bullion packs
**Reason**: Minimum row thresholds are retired.

**Migration**: Schema and uniqueness checks stay in the compiler. Coverage uses checklists.
