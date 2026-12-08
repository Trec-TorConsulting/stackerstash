# Spec Delta

## ADDED Requirements

### Requirement: Complete US circulating and classic date/mint mintage corpus
The system SHALL maintain local numismatic reference rows for US circulating and classic CORE series at date+mint granularity, including mintage when published, valid mint marks, composition, diameter/weight norms, designer when known, and key/semi-key flags.

#### Scenario: Lookup returns mintage for a common date/mint
- **WHEN** local matching resolves a US coin identified by series, year, and mint mark present in the CORE corpus
- **THEN** the match returns that date/mint’s mintage (when published) and physical composition/diameter without calling external APIs

#### Scenario: Key and semi-key dates are flagged in the corpus
- **WHEN** the corpus includes widely recognized key or semi-key issues for a CORE series
- **THEN** those rows set `is_key_date=true` (or an equivalent semi-key marker in `extra_specs`) so matchers and registry checklists can surface them offline

#### Scenario: CORE series coverage includes major US types
- **WHEN** an operator inspects CORE US numismatic coverage after corpus load
- **THEN** Lincoln cents, Buffalo nickels, Mercury/Roosevelt dimes, Standing/Washington quarters, Walking/Franklin/Kennedy halves, Morgan and Peace dollars, and modern bullion eagles (by year/mint where distinct) are represented

### Requirement: Major die variety and mint-error reference corpus
The system SHALL maintain local VARIETY/error reference rows for major cataloged die varieties and mint errors (including representative VAM, Cherrypickers FS, CONECA DDO/DDR/RPM/OMM, and famous mint errors such as 1955 DDO, 1937-D Three-Legged, 1943 copper cent diagnostics) with catalog identifiers, parent date/mint linkage, and diagnostic checkpoints—not glossary definitions alone.

#### Scenario: Famous error resolves from local variety corpus
- **WHEN** extracted text or hints identify a 1955 Doubled Die Lincoln Cent or 1937-D Three-Legged Buffalo
- **THEN** local matching returns the variety/error record with catalog identifiers and diagnostic checkpoints with zero AI tokens

#### Scenario: Morgan date/mint surfaces major VAM candidates
- **WHEN** a Morgan Dollar year and mint mark match has cataloged major VAMs in the local corpus
- **THEN** the match payload includes those VAM candidates rather than only a type-level Morgan series row

### Requirement: Complete modern bullion and vintage hallmark corpus
The system SHALL expand local bullion reference beyond type-only presets to cover major sovereign and private products (ASE/AGE/Buffalo, Maple, Britannia, Krugerrand, Libertad, and common fractional sizes) with weight, purity, diameter, and security features, plus vintage Engelhard/Johnson Matthey and comparable hallmark/prefix variants as distinct collectible records.

#### Scenario: Standard 1 oz sovereign bullion matches offline
- **WHEN** OCR or intake text identifies an American Silver Eagle, Maple Leaf, or Krugerrand with weight/purity cues
- **THEN** local matching resolves metal, fine troy oz, diameter, and mint security features without external APIs

#### Scenario: Vintage Engelhard prefix is not treated as generic melt-only
- **WHEN** text contains a cataloged Engelhard P-series or C-series hallmark/prefix
- **THEN** local matching resolves the vintage bar variant and collector-oriented metadata rather than only a generic 1 oz silver bar preset

### Requirement: Bulk corpus seed and sync with match-cache invalidation
The system SHALL load the complete factual corpus via fixture packs and/or bulk upsert during static/weekly sync, record `ReferenceSyncLog` entries with row counts per domain, and invalidate versioned static match caches after successful upserts without blocking Redis `KEYS`.

#### Scenario: Weekly sync loads expanded numismatic fixtures
- **WHEN** weekly static sync executes after the complete corpus packs are present
- **THEN** it upserts the expanded numismatic/variety rows, logs per-domain counts, and bumps the match-cache namespace version

#### Scenario: Partial upstream failure retains prior complete corpus
- **WHEN** a sync domain fails validation or network fetch
- **THEN** previously persisted valid rows for that domain remain queryable and the failure is recorded in `ReferenceSyncLog`

## MODIFIED Requirements

### Requirement: Server-hosted static collectible reference catalog
The system SHALL maintain an authoritative, server-side static reference dataset covering US and world coins at date/mint (not type-only) granularity for CORE series, bullion rounds and bars, Goldback denominations and state series, paper banknotes, constitutional silver, grading slab formats, mintage figures, major varieties/errors, and physical constants, and expose fast local matching against extracted text and hints. Demo-scale seed rows alone SHALL NOT satisfy this requirement.

#### Scenario: Match standard bullion or Goldback from extracted text
- **WHEN** local OCR or barcode parsing extracts identifying text such as a Goldback state and denomination or a standard bullion weight, purity, and series
- **THEN** the server resolves category, title, country, denomination, metal type, weight, purity, and physical specs directly from the static reference catalog with zero AI tokens

#### Scenario: Match standard coin specifications and physical metrics
- **WHEN** item details or extracted text match a cataloged US or world coin entry at series/year/mint granularity (e.g., 1921-D Morgan Dollar, 1916-D Mercury Dime)
- **THEN** the system retrieves gross weight, net precious metal weight (ASW/AGW), composition, diameter, thickness, edge style, mintage, key-date flag, and valid mint marks without external API or AI calls

#### Scenario: Match paper banknote catalog and signature attributes
- **WHEN** extracted text or manual input specifies a US or world banknote series, denomination, or catalog number (Friedberg or Pick number)
- **THEN** the system resolves seal type and color, size class and dimensions, and Treasury signature combination directly from the static banknote dataset

#### Scenario: Resolve grading designations and physical constants
- **WHEN** an item includes a Sheldon 1–70 grade, strike/paper designation (e.g., DMPL, FS, FB, FBL, EPQ, PPQ, Star), or weight/density conversion query
- **THEN** the system validates the modifier against the static grading dictionary and computes exact weights and densities using hardcoded physical constants

#### Scenario: No confident static catalog match
- **WHEN** extracted hints do not meet the match threshold for any static reference entry
- **THEN** the system returns no static match and allows downstream identification tiers to proceed

#### Scenario: Corpus size exceeds demo seed scale
- **WHEN** an operator inspects static numismatic coverage after complete corpus load
- **THEN** CORE US series are represented by date/mint rows numbering far beyond the historical seven-row demo fixture, and variety/error kind rows exist as first-class records
