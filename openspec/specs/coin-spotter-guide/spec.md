# coin-spotter-guide Specification

## Purpose

Compiles the 15 curated static knowledge workbooks into versioned Django packs and a SHA-256-verified offline SQLite/JSON bundle, and surfaces deterministic "what to check on this coin" spot checks during scan identification.

## Requirements

### Requirement: Reproducible 15-sheet corpus build compiler
A stdlib-only compiler script SHALL ingest all 15 Excel workbooks in `Inputs/`, repair column-alignment and Excel date-fraction defects, validate regexes, troy-ounce math, and `ref_key` uniqueness, and emit versioned fixture packs plus a SHA-256-verified SQLite and chunked JSON offline bundle.

#### Scenario: Compiler repairs and validates all 15 sheets
- **WHEN** `python3 scripts/compile_static_corpus.py` runs against `Inputs/`
- **THEN** every row aligns to its header count, Part 14 Excel-mangled fractions are restored, all regexes compile, troy-ounce conversions pass within tolerance, and `compiled/manifest.json` records matching SHA-256 hashes for all 14 JSON chunks and `stackerstash_corpus.sqlite`

#### Scenario: Unique ref_keys across all fixture packs
- **WHEN** the compiler merges the new packs with existing packs
- **THEN** no duplicate `ref_key` exists across `backend/apps/catalog/fixtures/reference/packs/`

### Requirement: Spotter pack covers US circulating errors and varieties
The static reference base SHALL include `numismatics/us_spotter_guide.json` with VARIETY rows for cents, nickels, dimes, quarters, and half dollars (merged with Part 4 VAM/FS/mint errors), each carrying a parent link, error type, and at least one diagnostic checkpoint.

#### Scenario: Cent varieties include diagnostics
- **WHEN** the reference catalog is seeded
- **THEN** it contains the 1944 steel cent (P/D/S), 1969-S, 1995, 1983, and 1984 doubled dies, 1992/1992-D Close AM, 1998-2000 Wide AM, and 1982-D Small Date copper, each with non-empty `diagnostics`

#### Scenario: Nickel, dime, quarter, and half varieties are present
- **WHEN** the reference catalog is seeded
- **THEN** it contains 1939 Doubled Monticello, 1942-D/Horizontal D, 1943/2-P, 1949-D/S, 1954-S/D, 2005-D Speared Bison, 1971 No S Proof, 1982 No P and No-S proof dimes, 2004-D Wisconsin Extra Leaf (High/Low), 2005-P Kansas "In God We Rust", 2005-P/D Minnesota Extra Tree, 1999-P Delaware Spitting Horse, 1974-D DDO half, 1964 Accented Hair, and No FG Kennedys

### Requirement: Key and semi-key tiers are explicit
Every date designated as key or semi-key in the standard table SHALL carry `is_key_date = true` and an explicit `key_tier` of `KEY_DATE` or `SEMI_KEY`.

#### Scenario: Target parent dates carry explicit key_tier
- **WHEN** Jefferson nickels (1938-D, 1938-S, 1939-D, 1939-S, 1950-D), Mercury dimes (1919-D, 1919-S), 1996-W dime, 1987-P/D Kennedy halves, and 2019-W/2020-W ATB quarters are loaded
- **THEN** each has `is_key_date = true` and a non-empty `key_tier`

### Requirement: Matcher returns prioritized spot checks
`match_static_reference` SHALL return a deduplicated, priority-ordered `spot_checks` list from variety, key-date/survival, transition-year, counterfeit, and banknote notes, SHALL omit hardcoded USD price ranges (`estimated_raw_value_range_usd`), SHALL include all curated `us_spot_` varieties without a DB match, and SHALL match series strictly on token boundaries (e.g., `Buffalo Nickel` vs. `Gold Buffalo`).

#### Scenario: 1944 cent gets magnet and weight check
- **WHEN** a 1944 Lincoln cent is matched
- **THEN** `spot_checks` includes a check mentioning the magnet test and 2.7 g steel versus 3.11 g copper

#### Scenario: 1982 cent and 1943 war nickel get transition checks
- **WHEN** a 1982 Lincoln cent or 1943 Jefferson war nickel is matched
- **THEN** the cent includes 3.11 g copper vs 2.5 g zinc and small/large date, and the nickel includes the large mint mark above Monticello and 35% silver

#### Scenario: No static USD price range leaks into spot checks
- **WHEN** `match_static_reference` or Vision enrichment attaches `spot_checks` for a Cherrypicker or VAM variety
- **THEN** `spot_checks` contains `rarity_tier` and diagnostic checkpoints only and omits `estimated_raw_value_range_usd`

#### Scenario: Gold Buffalo does not trigger Buffalo Nickel diagnostics
- **WHEN** a `2024 American Gold Buffalo` is matched
- **THEN** `spot_checks` does NOT contain `1937-D Three-Legged Buffalo Nickel` or nickel variety diagnostics

#### Scenario: Vision-only enrichment still surfaces all curated spotter varieties
- **WHEN** `attach_spot_checks_to_candidate` runs with `specs=None` for a `1969-S Lincoln Cent` or `1982-D Small Date Copper Cent` or `2004-D Wisconsin Quarter`
- **THEN** the matching curated variety diagnostic is returned from the compiled `varieties_errors` table

#### Scenario: Unknown coin returns empty spot checks
- **WHEN** no static reference match exists
- **THEN** `spot_checks` is empty and no error is raised

### Requirement: Offline reference bundle endpoints are allowlisted
The reference API SHALL serve `offline-manifest` and `offline-chunk/{chunk_name}` from the compiled bundle and reject any chunk name not declared in `manifest.json`.

#### Scenario: Valid chunk served and traversal rejected
- **WHEN** an authenticated user requests `/api/v1/catalog/reference/offline-manifest` and `/api/v1/catalog/reference/offline-chunk/varieties_errors`
- **THEN** both return HTTP 200 JSON, while an unknown or traversal name returns HTTP 404

### Requirement: Scan and Add shows spot checks and TypeScript offline cascade
The frontend SHALL provide a SHA-256-synced IndexedDB offline cascade (`runLocalReferenceCascade`) and a "Check your coin" panel on Scan & Add that confirms a variety into `variety`, `error_type`, and `fs_number`/`vam_number` without sending `spot_checks` to `createItem`.

#### Scenario: Confirming a variety fills item fields without persisting spot_checks
- **WHEN** a user views the "Check your coin" panel and clicks "Confirm variety" on a variety check
- **THEN** the form updates `variety`, `error_type`, and catalog number (`fs_number` or `vam_number`), and submitting the item omits `spot_checks` from the `createItem` payload

### Requirement: Clean integer years and Overton/Sheldon starter coverage in varieties corpus
The compiled `varieties_errors` table SHALL store normalized integer `year` values (never Excel float strings such as `"1878.0"`), SHALL include starter clean-room rows for Overton (`O-*`) Capped Bust Half Dollars and Sheldon (`S-*`) Early Large Cents, and SHALL include every curated `us_spot_` variety row with structured `error_classification` and `pmd_type` hints.

#### Scenario: No float-formatted years or missing spotter rows
- **WHEN** the compiled `varieties_errors` dataset is validated
- **THEN** every populated `year` parses as a strict 4-digit integer, zero rows contain `estimated_raw_value_range_usd`, Overton and Sheldon attribution rows are present, and all 36 `us_spot_` varieties are present
