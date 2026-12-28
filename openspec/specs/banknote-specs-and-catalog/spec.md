# banknote-specs-and-catalog Specification

## Purpose
Defines structured banknote and paper currency metadata, fancy serial classification, catalog reference matching, and dedicated banknote specification UI presentation.

## Requirements

### Requirement: Banknote specifications metadata schema
The system SHALL support and persist structured paper currency attributes on `PAPER` items (and banknote `SLAB` items), including country/issuing authority, denomination, series year, series name, issuing bank or Federal Reserve District, serial number, fancy serial type, Friedberg/Pick catalog numbers, and paper quality designations.

#### Scenario: Cataloging a paper banknote with structured currency attributes
- **WHEN** a user creates or edits a `PAPER` item with country="United States", denomination="$20", series year="1934", series="Federal Reserve Note", issuing bank="New York (B2)", and serial number="B12345678A"
- **THEN** the system persists and exposes these structured banknote attributes without requiring bullion melt weight or coin physical parameters

#### Scenario: Recording banknote third-party grading and paper quality designations
- **WHEN** a banknote is certified by PMG or PCGS Banknote with an adjectival grade (e.g. "Gem Uncirculated 66") and paper quality designation (e.g. "EPQ" or "PPQ")
- **THEN** the system stores the certification number, grade, and paper quality designation, displaying them prominently in the banknote specs

### Requirement: Dedicated Banknote Specifications UI panel
The system SHALL render a dedicated `Banknote Specifications` card on `ItemDetailPage` for `PAPER` items (and banknotes in `SLAB` or holder form) displaying country, denomination, series year, issuing bank/district, serial number, catalog numbers, signatures, and holder sizing, in place of the coin-oriented `Numismatic Specifications` card.

#### Scenario: Viewing a paper currency item detail page
- **WHEN** a user opens `ItemDetailPage` for a `PAPER` item
- **THEN** the system renders the `Banknote Specifications` panel displaying note-relevant metadata and hides coin-specific fields including mint mark, diameter, thickness, composition, edge type, and VAM variety

#### Scenario: Viewing a PMG-graded slabbed banknote
- **WHEN** a user views a `SLAB` item whose grading service is `PMG` or `PCGS_BANKNOTE`
- **THEN** the system renders the `Banknote Specifications` panel with slab certification verification link and PMG large banknote holder dimensions

### Requirement: Banknote fancy serial number and star run detection
The system SHALL identify and display collectible fancy serial number classifications (such as Star Note ★, Radar, Repeater, Binary, Low Serial, Solid, or Ladder) on `PAPER` items when a serial number is provided.

#### Scenario: Identifying a star note serial number
- **WHEN** a user views or imports a paper currency item with a serial number ending in a star (e.g., "B01234567*")
- **THEN** the banknote specifications UI displays a visible "Star Note" badge indicating a replacement print run

### Requirement: Goldback and Silverback under Paper Currency
The system SHALL classify Goldbacks and Silverbacks as Paper Currency taxonomy branches (`Paper Currency / Goldback` and `Paper Currency / Silverback`), distinct from fiat World banknotes, while reusing note-oriented capture reticles and cutouts.

#### Scenario: Goldback path
- **WHEN** an item is identified as a Goldback
- **THEN** the suggested taxonomy path is under `Paper Currency / Goldback`

#### Scenario: Silverback path
- **WHEN** an item is identified as a Silverback (silver-backed note-style product)
- **THEN** the suggested taxonomy path is under `Paper Currency / Silverback`

#### Scenario: World note under Paper / World / country
- **WHEN** a fiat or world banknote has a resolved issuing country
- **THEN** the suggested path is under `Paper Currency / World / <country>` (with further denomination/series nodes when known)

### Requirement: Automated fancy serial and star note OCR detection
During Vision AI or RapidOCR banknote intake, the system SHALL parse extracted serial numbers through a deterministic classifier to auto-tag `STAR_NOTE`, `RADAR`, `REPEATER`, `SOLID`, `BINARY`, `LADDER`, and `LOW_SERIAL` (`< 1000`), and expose dedicated `pick_number` and `friedberg_number` fields.

#### Scenario: Vision scan detects a Radar Star Note
- **WHEN** a user scans a `$1` Federal Reserve Note and OCR extracts serial `B12344321*`
- **THEN** the intake prefill automatically sets `serial_number = "B12344321*"` and attaches `STAR_NOTE` and `RADAR` fancy-serial badges

### Requirement: Complete local US paper and Goldback factual corpus
The system SHALL maintain a local banknote reference corpus covering CORE US small-size and widely collected large-size types with Friedberg numbers where applicable, seal/signature combinations when distinct, FRB district metadata, Goldback state/year matrix with exact gold weight, and BEP Star Note print-run scarcity rows sufficient for offline paper identification—without storing commercial note price guides.

#### Scenario: Friedberg match resolves offline
- **WHEN** intake or OCR provides a Friedberg number present in the local corpus (for example FR-1600)
- **THEN** local matching returns denomination, series, seal attributes, and size class without external APIs

#### Scenario: Star Note scarce run flagged locally
- **WHEN** a US note’s series, denomination, district, and serial range match a cataloged scarce Star Note run
- **THEN** the local corpus returns `print_run_size` and `is_scarce_run=true` for that run

#### Scenario: Goldback state series resolves weight offline
- **WHEN** text identifies a Goldback state and denomination
- **THEN** local matching returns the state series metadata and exact 24K gold weight (`denomination / 1000` ozt) with zero AI tokens

### Requirement: Expanded world Pick index for CORE collecting countries
The system SHALL include Pick-number index rows for CORE world paper commonly held by Stacker Stash users (at minimum major modern USD alternatives and widely traded world notes curated into the fixture packs), sufficient to resolve country, denomination, and Pick number offline for those entries.

#### Scenario: Curated world Pick entry matches offline
- **WHEN** a note provides a Pick number present in the curated local world index
- **THEN** matching returns country, denomination, and catalog metadata without calling Numista or other BYOK APIs

### Requirement: Persist fancy serial and catalog analysis on the item
The system SHALL write deterministic fancy-serial classifications, Star Note scarcity flags when known, and resolved Friedberg/Pick numbers onto the `PAPER` (or banknote slab) item when those facts are produced during intake, reference analysis, or appraisal—using `fancy_serial_tags`, `friedberg_number`, `pick_number`, and related fields/attributes—rather than only returning them from ephemeral reference API responses.

#### Scenario: Fancy serial classification saved with the note
- **WHEN** a US note with serial `B 77777777 A` is saved or appraised and the analyzer classifies it as Solid (or equivalent)
- **THEN** `fancy_serial_tags` on the item includes that classification for later detail views

#### Scenario: Friedberg from static match saved on the item
- **WHEN** intake matches a local banknote reference row with a Friedberg number and the item field is empty
- **THEN** `friedberg_number` is persisted with static provenance semantics consistent with other specs

### Requirement: Silverbacks carry a published silver weight
The system SHALL keep Silverbacks under Paper Currency and SHALL set metal to silver, the published purity, and the fine troy-ounce weight from the reference row for that denomination. The system SHALL NOT copy the Goldback rule of denomination divided by 1000 onto a Silverback. A Silverback denomination with no published silver weight SHALL stay a paper note and SHALL be marked missing weight.

#### Scenario: Known Silverback denomination
- **WHEN** a user saves a Silverback whose denomination matches a reference row with a silver weight
- **THEN** the item is paper, metal is silver, and the fine weight is the published silver weight

#### Scenario: Unknown Silverback denomination
- **WHEN** a user saves a Silverback whose denomination has no published silver weight
- **THEN** the item stays paper and is marked missing weight instead of receiving a guessed gold or silver amount

### Requirement: Fiat notes stay without melt weight
The system SHALL leave ordinary banknotes, including Federal Reserve notes, without a gold, silver, platinum, palladium, or copper weight.

#### Scenario: Note is not a Goldback or Silverback
- **WHEN** a user saves a Federal Reserve note
- **THEN** the item has no fine metal weight

### Requirement: Single serial analyzer, BEP Star Note rarity lookup, and signature matrix
The system SHALL consolidate `grading/banknote.py` onto `reference_data/banknote_guru.py`, SHALL query `StaticBanknoteSpec(record_kind="STAR_RUN")` by `(series, denomination, frb_district, serial_range_start..end)` to assign BEP print-run Star Note rarity tiers (`COMMON` | `SEMI_SCARCE` | `SCARCE` | `RARE`), and SHALL validate US FRN `(series_year, treasurer_signature, secretary_signature)` pairs against public-domain BEP records.

#### Scenario: Star Note serial resolves actual BEP run rarity
- **WHEN** `analyze_us_serial()` evaluates a Star Note matching a `<= 640,000` print run in `StaticBanknoteSpec`
- **THEN** it returns `is_star_note = true`, `star_note_rarity_tier = RARE`, and the matching print run size instead of a flat hardcoded `"SCARCE"` label

#### Scenario: Invalid FRN signature pairing triggers mismatch warning
- **WHEN** a user submits a `2017A` FRN with an incompatible Treasurer/Secretary signature pair
- **THEN** the validator flags the signature mismatch for authentication review

### Requirement: Unified 12-state Goldback registry and exact fractional math
All backend, Web, and Mobile modules SHALL share `goldback.py`'s canonical state list and exact fine-gold weights (`1/4 = 0.00025`, `1/2 = 0.0005`, `1 = 0.001`, `2 = 0.002`, `5 = 0.005`, `10 = 0.01`, `25 = 0.025`, `50 = 0.05`, `100 = 0.1` ozt), and both Web and Mobile SHALL provide an interactive Goldback denomination picker, FRB `A1`–`L12` decoder, and banknote edit controls.

#### Scenario: 1/2 Goldback resolves to 0.0005 ozt everywhere
- **WHEN** a `1/2 Goldback` is parsed, saved, or compiled across backend, Web, or Mobile
- **THEN** its fine gold weight is exactly `0.0005 ozt` (`1/2000 ozt`, `0.01555 g`) and `1 Goldback` is `0.001 ozt` (`1/1000 ozt`)

### Requirement: Comprehensive BEP Star Note print-run matrix and expanded banknote rules
`us_star_runs.json` SHALL contain at least 250 public BEP Star Note records covering 1928–2024 U.S. Silver Certificates (including `1957-B`) and Federal Reserve Notes, `banknote_rules.csv` SHALL contain at least 75 rows including major world banknotes, and `lookup_star_note_run()` SHALL normalize series-year hyphens and denomination symbols.

#### Scenario: 1957-B Silver Certificate Star Note resolves print-run rarity tier
- **WHEN** `lookup_star_note_run("1957-B", "$1", "", 123456)` is called against seeded `StaticBanknoteSpec`
- **THEN** it returns the matching print run size and `star_note_rarity_tier`

### Requirement: Complete BEP Star Note and World Banknote Security Matrix
The banknote corpus SHALL contain at least 1,400 BEP Star Note runs covering `$1–$100` (1928–2026, districts A–L) and at least 220 rows in `banknote_rules.csv` covering U.S. classes plus 60+ world countries with security diagnostics and demonetization flags.

#### Scenario: Star note and world banknote rules sync cleanly
- **WHEN** `compile_static_corpus.py` and `seed_static_reference_catalog()` execute
- **THEN** Postgres stores at least 1,400 `STAR_RUN` records and at least 220 banknote rule records
