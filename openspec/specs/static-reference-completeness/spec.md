# static-reference-completeness Specification

## Purpose
Defines completeness, coverage tiers, and licensed-safe content boundaries for Stacker Stash’s local factual reference corpus so identification and enrichment can resolve offline without reconstructing commercial price guides.

## Requirements

### Requirement: Completeness tiers for factual reference coverage
The system SHALL maintain a published completeness model for local reference data with at least three tiers—`CORE` (required for every covered category to ship), `EXTENDED` (major varieties, star runs, vintage hallmarks, ancient norms), and `INDEX` (set/franchise indexes and lookup stubs)—and SHALL report per-domain coverage counts and last sync provenance for operators.

#### Scenario: Operator views reference coverage status
- **WHEN** an authenticated operator requests reference sync/coverage status
- **THEN** the response includes per-domain record counts (US coins by series, varieties, banknotes, Goldbacks, bullion, cards), completeness tier for each domain, `last_synced_at`, and `source_name` without exposing third-party API secrets

#### Scenario: CORE tier is insufficient when only demo seeds exist
- **WHEN** a domain’s local corpus contains only demo/seed rows below the CORE coverage threshold for that domain
- **THEN** coverage status marks that domain as incomplete and weekly/static sync continues to treat the domain as needing corpus expansion

### Requirement: Facts-only local corpus (no commercial price-guide recreation)
The system SHALL store and sync factual collectible metadata suitable for identification and education (identity, mintage, key/semi-key flags, physical specs, variety/error diagnostics, catalog numbers, authentication constants) and SHALL NOT recreate or bulk-store Red Book, Greysheet, CDN, or equivalent wholesale/retail price-guide grids as static local tables.

#### Scenario: Price guide grids remain out of static corpus
- **WHEN** weekly or static reference sync runs
- **THEN** it upserts factual identity/spec/mintage/variety records and does not insert Red Book or Greysheet price-by-grade matrices into static reference tables

#### Scenario: Valuation continues via existing live paths
- **WHEN** an item needs a market value
- **THEN** valuation continues to use existing live/BYOK/comps/spot paths rather than a locally stored commercial price guide

### Requirement: Licensed-safe and attributable public sources
The system SHALL prefer public-domain, government, mint-published, and explicitly licensed or terms-compliant open datasets for bulk factual rows, record `source_name` / provenance on every static record, and SHALL NOT scrape copyrighted guidebook prose or proprietary price tables into the corpus.

#### Scenario: Each static row carries provenance
- **WHEN** a static numismatic, banknote, or card reference row is upserted
- **THEN** it stores a non-empty `source_name` (or equivalent provenance) identifying the curated fixture pack or permitted public feed

#### Scenario: Copyrighted guidebook text is not ingested
- **WHEN** a sync or seed job is configured for the factual corpus
- **THEN** it does not ingest copyrighted Red Book / Cherrypickers narrative prose or proprietary price columns as corpus content

### Requirement: Match payloads expose completeness fields
The system SHALL return, on confident static catalog matches, the factual fields needed for thorough identification—including mintage when known, key/semi-key flag, physical specs, catalog numbers, and any cataloged variety/error candidates for that date/mint—without requiring an external API call.

#### Scenario: Key-date coin match returns mintage and flag
- **WHEN** local matching resolves a cataloged key date such as an 1893-S Morgan Dollar or 1909-S VDB Lincoln Cent
- **THEN** the match payload includes mintage (when known), `is_key_date=true`, composition/diameter (when known), and zero external API calls

#### Scenario: Date/mint with major varieties returns candidates
- **WHEN** local matching resolves a date and mint with cataloged major varieties (for example 1955 DDO Lincoln or 1937-D Three-Legged Buffalo)
- **THEN** the match payload includes the matching variety/error candidate list with catalog identifiers (VAM/FS/CONECA/error type) and diagnostic checkpoints
