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

### Requirement: Collection and set definition packs as CORE coverage
The system SHALL maintain factual collection/set definition packs (set key, slots, match criteria, coverage tier) as a first-class reference domain for every vault category the product scans and houses. Demo-scale stubs alone SHALL NOT satisfy CORE for actively identified categories.

#### Scenario: Operator coverage includes collection packs
- **WHEN** an authenticated operator requests reference coverage status
- **THEN** the response includes collection/set-definition domain counts and completeness tier alongside existing domains

#### Scenario: Lincoln date/mint pack is queryable offline
- **WHEN** completeness or identify resolves a Lincoln Memorial Cent series against local packs
- **THEN** date/mint slots are available without an AI call

### Requirement: Auto-promote trusted global learnings into static packs
When a global learning cache entry for a set checklist or item→set membership meets configured confidence and reuse thresholds, the system SHALL upsert those factual slots into the static collection corpus with provenance marking the learning source name (not any vault or user). Failed or low-confidence AI payloads SHALL NOT promote.

#### Scenario: High-reuse learning becomes static
- **WHEN** a cached set checklist has been successfully reused across multiple vaults above the promote threshold and passes validation
- **THEN** the slots are upserted into the static collection pack domain with non-vault provenance

#### Scenario: Low-confidence learning is not promoted
- **WHEN** a learning entry is below the confidence floor or failed validation
- **THEN** it remains cache-only or is discarded and is not written into static CORE packs

### Requirement: Collection packs appear in coverage status
Operator reference coverage status SHALL include a `collection_packs` domain with pack count, slot count, completeness tier, and min-row gate so demo-only sample packs cannot mark the domain complete.

#### Scenario: Coverage lists collection packs
- **WHEN** an authenticated operator requests reference coverage status after CORE pack seed
- **THEN** the response includes `collection_packs` with counts and `complete` based on configured thresholds

### Requirement: Raised CORE coverage floors after guru load
After guru corpus load, CORE domains for `us_coins`, `bullion`, and `cards` SHALL use min_row thresholds that exceed prior demo-era floors so incomplete installs remain marked incomplete.

#### Scenario: Demo-only DB still incomplete
- **WHEN** only legacy root demo fixtures are loaded
- **THEN** coverage status reports incomplete for us_coins and/or collection_packs

### Requirement: Coverage thresholds for expanded US Mint, fractional, and world bullion packs
The system SHALL register all new US Mint (1793–present), fractional manufacturer, Silver Proof Set, OGP, and World LMU/Sovereign packs in `manifest.json` and enforce pack schema integrity and minimum row thresholds in completeness tests.

#### Scenario: Validating expanded pack manifest and row counts
- **WHEN** the static reference completeness check or `seed_static_reference` runs
- **THEN** every pack listed in `manifest.json` loads without duplicate `ref_key` collisions and satisfies the updated US Mint, fractional, and world bullion coverage thresholds

### Requirement: Version-controlled clean-room CSV/YAML corpus source of truth
The repository SHALL maintain human-readable, facts-only CSV/YAML source files under `data/corpus/` with per-table `source_name` and `license` provenance, zero copyrighted prose, zero static USD price columns, and all previously corrupted Part 7, 8, 9, 14, 15, and Extended rows repaired.

#### Scenario: CI builds corpus reproducibly without private Excel files
- **WHEN** `make compile-corpus` runs on a clean checkout containing `data/corpus/` (without `Inputs/`)
- **THEN** it compiles with zero errors, verifies all foreign keys, regexes, integer years, and troy-ounce/gram/grain math (`<= 1%`), and emits deterministic SHA-256 hashes

#### Scenario: Part 8 world/ancient rows retain keywords and diagnostics
- **WHEN** `world_ancient_taxonomy.csv` is compiled
- **THEN** all 21 repaired Part 8 rows contain non-empty OCR keywords and diagnostic attribution rules

### Requirement: Normalized relational SQLite build artifact (not committed as binary)
The build compiler SHALL output typed relational SQLite tables (`coin_master_catalog`, `metallurgy_specs`, `varieties_and_errors`, `slab_and_barcode_rules`, and asset-class tables) with foreign keys, B-tree indexes, derived `asw_ozt`/`agw_ozt` columns, gzip compression, content-addressed JSON chunks, and a SHA-256 `manifest.json` as a build/release artifact rather than committing binary `.sqlite` files to git.

#### Scenario: SQLite bundle supports indexed relational joins
- **WHEN** `stackerstash_corpus.sqlite` is opened by a client or test
- **THEN** `coin_master_catalog`, `metallurgy_specs`, `varieties_and_errors`, and `slab_and_barcode_rules` exist as typed relational tables with indexed join keys (not generic `payload_json` blobs)

### Requirement: LBMA Good Delivery and sovereign bullion refiner registry
The static corpus SHALL include a normalized bullion refiner registry covering LBMA Good Delivery refiners (`PAMP Suisse`, `Valcambi`, `Perth Mint`, `Argor-Heraeus`, `Metalor`), sovereign mints, and major boutique refiners (`Engelhard`, `Johnson Matthey`, `Geiger`, `Sunshine Minting`) with standard bar dimensions, assay card dimensions, purities (`995.0`–`999.9`), and accreditation tier for offline OCR normalization.

#### Scenario: Refiner alias normalizes OCR bar stamp locally
- **WHEN** OCR reads `"PAMP SUISSE 100g 999.9 FINE GOLD"`
- **THEN** local lookup resolves `refiner_id = pamp_suisse`, `refiner_accreditation = LBMA_GD`, standard purity `0.9999`, and assay card dimensions

### Requirement: Expanded U.S. date/mint mintage and survival catalog synced to Postgres
The static corpus SHALL include at least 900 U.S. Mint date/mint rows in `coin_master_catalog.csv` with `original_mintage`, `survival_estimate_total`, `survival_estimate_ms`, and `key_date_tier` (covering classic through 2026 Semiquincentennial releases), and `seed_static_reference_catalog()` SHALL sync those values onto `StaticNumismaticSpec`.

#### Scenario: Seeding populates mintage and survival counts on StaticNumismaticSpec
- **WHEN** `seed_static_reference_catalog()` runs
- **THEN** matching U.S. `StaticNumismaticSpec` records receive non-null `mintage` and `survival_estimate_total` values from `coin_master_catalog.csv`

#### Scenario: Vault enrichment resolves survival counts even without static_ref_key
- **WHEN** `enrich_item_from_new_corpus_fields()` runs on a `1921-D Morgan Dollar` without `static_ref_key`
- **THEN** the item receives `mintage`, `survival_estimate_total`, and `key_date_tier` from the compiled `coin_master_catalog.json` index

### Requirement: Expanded world and ancient coinage taxonomy
`data/corpus/world_ancient_taxonomy.csv` SHALL contain at least 120 clean-room rows spanning at least 20 countries and ancient empires (including 1.5 oz Austrian Silver Philharmonic, Mexico 1957–1967 Peso, Greece Drachma, and pre/post-2016 Chinese Pandas), compiled cleanly into `corpus_world_and_ancient.json` and seeded into `StaticNumismaticSpec`.

#### Scenario: World coinage lookup resolves Austria Philharmonic and Greece Drachma
- **WHEN** `compile_static_corpus.py` compiles `world_ancient_taxonomy.csv`
- **THEN** the compiled `world_ancient` chunk and `corpus_world_and_ancient.json` contain at least 120 rows including Austria 1.5 oz Philharmonic, Mexico Peso, and Greece Drachma entries

### Requirement: Expanded bullion refiner registry and dynamic CSV matching
`data/corpus/bullion_refiners.csv` SHALL contain at least 200 refiner and bar-size rows with `dimensions_mm`, `purity`, and `ocr_keywords` (including Geiger Edelmetalle squares, Valcambi CombiBars, Element Bars CP Grade 1 Titanium 1kg, Mount Everest Mint, and fractional gold assay cards), and `lookup_refiner_stamp()` SHALL match dynamically across all CSV rows.

#### Scenario: Dynamic lookup resolves Titanium 1kg bar and Geiger 50g dimensions
- **WHEN** `lookup_refiner_stamp("1000g Titanium Bar, Cp Grade 1")` or `lookup_refiner_stamp("Geiger Edelmetalle 50g Silver Bar")` is called
- **THEN** it returns the matching `refiner_id`, `canonical_name`, `refiner_accreditation`, and non-empty `bar_dimensions_mm`

### Requirement: Full Compiled Corpus Sync Into Postgres
The static reference seeder SHALL upsert all rows from compiled `coin_master_catalog`, `world_ancient`, `banknotes`, `bullion_refiners`, `varieties_errors`, and `tcg_packs` datasets into Postgres and bump `ref:match:version` without introducing any static USD price fields.

#### Scenario: Expanded corpus rows are persisted on seed
- **WHEN** `seed_static_reference_catalog()` runs after corpus compilation
- **THEN** Postgres contains all rows from world/ancient, banknotes, bullion refiners, varieties, U.S. coin master catalog, and compiled TCG/Sports packs
- **AND** `ref:match:version` is incremented so cached snapshots refresh automatically

### Requirement: Comprehensive U.S. Coinage Date and Survival Matrix
`data/corpus/coin_master_catalog.csv` SHALL contain at least 2,600 clean-room U.S. coinage and modern bullion rows spanning 1793–2026 with `original_mintage`, `survival_estimate_total`, `survival_estimate_ms`, and `key_date_tier` fields and zero USD price columns.

#### Scenario: Complete U.S. series coverage compiles cleanly
- **WHEN** `scripts/compile_static_corpus.py` compiles `coin_master_catalog.csv`
- **THEN** the output chunk contains at least 2,600 rows spanning classic silver/copper, pre-1933 gold, commemoratives, and modern bullion releases

### Requirement: Comprehensive Bullion Refiner and Assay Dimension Registry
`data/corpus/bullion_refiners.csv` (mirrored to `backend/apps/catalog/reference_data/bullion_refiners.csv`) SHALL contain at least 450 rows covering LBMA active/former refiners, sovereign mints, vintage pours, and alternative metals with dimensions and security-feature metadata.

#### Scenario: Refiner lookup resolves dimensions and security metadata
- **WHEN** `lookup_refiner_stamp()` runs against major LBMA, sovereign, vintage pour, or Element metal bars
- **THEN** it returns canonical `refiner_id`, accreditation, standard purity, and `bar_dimensions_mm`

### Requirement: Expanded World and Ancient Taxonomy Corpus
`data/corpus/world_ancient_taxonomy.csv` SHALL contain at least 400 clean-room rows spanning 60+ world countries/regions and ancient Greek, Roman, Byzantine, and Medieval coinage aligned with open numismatic concepts.

#### Scenario: World and ancient taxonomy compiles and syncs to Postgres
- **WHEN** `compile_static_corpus.py` and `seed_static_reference_catalog()` execute
- **THEN** at least 400 world and ancient taxonomy rows are compiled and indexed in `StaticNumismaticSpec`
