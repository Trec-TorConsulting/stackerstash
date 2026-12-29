# server-reference-cache Specification

## Purpose
Provides a server-hosted static reference catalog for common coins, bullion, Goldbacks, and grading slabs, paired with perceptual-hash and certification caches so repeated lookups and standard items resolve locally without external API or AI calls.

## Requirements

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

### Requirement: Perceptual image hash identification cache
The system SHALL cache successful item identification candidates keyed by normalized image content hash (SHA-256) and perceptual hash (`dHash`) so identical or visually equivalent re-submissions return immediately without calling AI providers.

#### Scenario: Exact or perceptual image cache hit
- **WHEN** a user submits an image whose SHA-256 or `dHash` matches a previously identified candidate in the workspace or shared cache
- **THEN** the system returns the cached candidate metadata immediately with zero external AI calls

### Requirement: Grading certification and numismatic metadata cache
The system SHALL cache verified grading slab certification lookups and external numismatic catalog enrichment responses on the server so repeated lookups resolve from cache. Licensed price values, raw provider bodies, and free-text numismatic query caches (including Numista) SHALL stay scoped to the originating workspace, using full SHA-256 query keys where the lookup is free text, so another vault cannot read them. Public cert identity facts SHALL also be readable from a deployment-wide cache keyed only by grading service and cert number. That shared row SHALL contain only grade, designation, year, denomination, series or title, mint mark, and catalog number. It SHALL NOT contain price, raw JSON, workspace id, item id, user id, or photos.

#### Scenario: Repeated lookup for an already cached certification number
- **WHEN** an item or intake submission references a grading service and certification number already present in the workspace's server cache
- **THEN** the system returns the cached grade, designation, and coin metadata without making an external network request

#### Scenario: Free-text or BYOK numismatic lookup cached strictly within the originating vault
- **WHEN** Vault A executes a BYOK numismatic or cert lookup (such as a Numista query or a PCGS cert query using Vault A's BYOK key)
- **THEN** Vault B cannot read Vault A's price, raw provider body, or Numista query cache

#### Scenario: Second vault reads identity only
- **WHEN** Vault A has successfully looked up a PCGS cert and Vault B later looks up the same cert number without a PCGS token
- **THEN** Vault B receives grade and identity facts from the shared cache and does not receive Vault A's price-guide value

#### Scenario: Verification URL is not a shared identity row
- **WHEN** a lookup returns only a verification URL
- **THEN** the system does not write a shared identity row

#### Scenario: Shared row expires
- **WHEN** a shared identity row is older than 30 days
- **THEN** it is not returned and the next authorized lookup may refresh it

### Requirement: Error coins, die varieties, and transition-year metal rules
The system SHALL maintain static reference entries for major coin die varieties (VAM, Cherrypickers' FS, CONECA DDO/DDR/RPM/OMM), error coin diagnostic checklists, and deterministic metal transition-year rules for US and world circulating coinage.

#### Scenario: Detect transition-year silver or copper composition locally
- **WHEN** an item is identified as a US coin with a transition-sensitive year (such as a 1964 quarter, 1967 Kennedy half dollar, 1943-P War Nickel, or 1981 Lincoln cent)
- **THEN** the system deterministically resolves its silver or copper alloy composition and fine metal content without calling AI or external APIs

#### Scenario: Surface known die variety and error diagnostics
- **WHEN** a coin matches a date and mint mark with cataloged major varieties (e.g., 1955 DDO Lincoln Cent, 1878 8TF Morgan VAM, 1937-D 3-Legged Buffalo)
- **THEN** the lookup response includes matching cataloged varieties and physical diagnostic checkpoints (such as weight or magnetism criteria)

### Requirement: Ancient and historical coinage reference
The system SHALL maintain static reference tables for ancient coinage covering Roman, Byzantine, and Greek rulers and reign periods, standard denomination metal/weight norms, catalog prefixes (RIC, Crawford, Sear, RPC, SNG), and Latin/Greek legend abbreviations.

#### Scenario: Decode ancient coin Latin legend abbreviations
- **WHEN** OCR text or user input contains standard Roman obverse abbreviations such as `IMP CAES`, `AVG`, `P M TR P`, `COS`, or `S C`
- **THEN** the system expands the legend abbreviations and maps matching ruler names to their historical reign date range locally with zero AI tokens

#### Scenario: Retrieve ancient denomination weight standards
- **WHEN** an ancient coin item references a standard denomination such as Denarius, Solidus, Sestertius, or Attic Tetradrachm
- **THEN** the system returns its typical metal, historical weight standard in grams, and applicable reference catalog prefixes

### Requirement: Paper currency fancy serial, Star Note, and charter analysis
The system SHALL deterministically analyze US paper currency serial numbers for fancy patterns and rarity tiers, resolve Federal Reserve Bank districts and print facilities, look up BEP Star Note print-run scarcity, and map National Bank Charter numbers.

#### Scenario: Detect fancy serial patterns with zero AI
- **WHEN** a user submits or saves a US banknote with a serial number such as `B 77777777 A`, `E 12344321 C`, or `L 00000042 *`
- **THEN** the system deterministically classifies matching fancy patterns (Solid, Radar, Low Serial, Binary, Ladder, Repeater, Birthday, Rotator, Bookends), assigns a rarity tier, and resolves the Federal Reserve Bank district (`B` = New York, `E` = Richmond, `L` = San Francisco)

#### Scenario: Evaluate BEP Star Note print-run scarcity
- **WHEN** a US banknote has a star (`*`) suffix matching a cataloged series, denomination, district, and serial range in the BEP Star Note reference table
- **THEN** the system returns the official run size (e.g., `320,000` vs. `3,200,000`) and flags scarce print runs locally

#### Scenario: Resolve National Bank Charter and Goldback matrix
- **WHEN** a note provides a US National Bank Charter number or a Goldback state and year
- **THEN** the system resolves the chartered bank name/city/state or the Goldback state series, Alpha/first-year flag, and exact 24K gold weight (`denomination / 1000` ozt)

### Requirement: Physical authentication, acoustic ping, and counterfeit alerts
The system SHALL store physical authentication reference metrics—including coin acoustic ping frequencies (Hz) only where a measured profile exists, magnetic response, Sigma electrical conductivity (% IACS / MS/m), mint security features, and high-risk counterfeit alert flags.

#### Scenario: Display authentication metrics for a bullion or classic coin
- **WHEN** a collector views or queries a cataloged coin or bar (such as a 2024 American Silver Eagle, Canadian Silver Maple Leaf, or Morgan Dollar)
- **THEN** the system exposes magnetic/conductivity properties, and mint anti-counterfeit features (such as Type 2 missing-reed notch or RCM Bullion DNA)

#### Scenario: Trigger high-risk counterfeit checklist warning
- **WHEN** an item matches a cataloged high-counterfeit-risk issue (such as 1909-S VDB cent, 1893-S Morgan Dollar, or 1 oz PAMP Fortuna in assay)
- **THEN** the system flags `is_high_counterfeit_risk=true` and surfaces authentication checkpoints without requiring an external API call

### Requirement: Vintage bullion refiner hallmarks and constitutional silver multipliers
The system SHALL maintain a static reference registry for collectible vintage bullion hallmarks (including Engelhard and Johnson Matthey serial prefixes and variants), major LBMA refiners, and exact constitutional silver face-value multipliers.

#### Scenario: Identify collectible vintage Engelhard or Johnson Matthey bar
- **WHEN** OCR text or item details contain a cataloged vintage bar prefix or hallmark (e.g., Engelhard `C`-series, `P`-series loaf, Waffle Back, or Johnson Matthey serialized bar)
- **THEN** the system resolves the refiner, variant series, and collector rarity tier so it is not misclassified as generic melt bullion

#### Scenario: Calculate fine silver weight from constitutional face value
- **WHEN** a user enters or queries a constitutional silver lot by face value (such as `$10 FV` US 90% quarters or `$5 FV` Canadian 80% silver)
- **THEN** the system computes exact fine troy ounces using static face-value multipliers (`0.715` circulated / `0.7234` uncirculated ozt per `$1 FV` US 90%; `0.60` ozt per `$1 FV` Canadian 80%)

### Requirement: Grading fee schedules, vintage slab generations, and CAC rules
The system SHALL store published grading service fee tiers and shipping buffers to compute deterministic `grading_upside_usd` ROI, identify vintage slab holder generations (e.g., PCGS Rattler, OGH, NGC Fatty), and resolve CAC Green/Gold Bean eligibility and verification URLs.

#### Scenario: Compute deterministic grading ROI from synced fee table
- **WHEN** the appraisal engine evaluates a raw coin, banknote, or trading card for `grading_upside_usd`
- **THEN** it looks up the applicable service tier fee, declared-value cap, and shipping buffer from `StaticGradingReference` instead of relying on hardcoded AI prompt guesses

#### Scenario: Identify vintage holder generation and CAC eligibility
- **WHEN** an item references a vintage slab holder descriptor (e.g., `OGH`, `Rattler`, `Doily`, `Fatty`) or a CAC verification cert
- **THEN** the system returns the holder generation era metadata and generates the deterministic CAC verification link when applicable

### Requirement: Storage, capsule, tube, and sleeve compatibility matrix
The system SHALL map physical item dimensions and categories to compatible storage supplies, including Air-Tite/Lighthouse coin capsule codes, standard Mint tube and monster box capacities, and graded slab outer dimensions.

#### Scenario: Recommend coin capsule and Mint tube capacity
- **WHEN** a collector queries storage fit for a coin with `diameter_mm = 40.6` (American Silver Eagle) or `diameter_mm = 38.1` (Morgan Dollar)
- **THEN** the system returns the matching Air-Tite direct-fit/ring capsule code (`H40.6` / `H38`) and standard Mint tube/monster box counts (`20 per tube / 500 per box`)

### Requirement: Static certification verification patterns and client-side barcode decoding
The system SHALL generate from the corpus synchronized cert verification URL templates, hyphen-preserving sanitization, barcode parsers, grading designations, and Goldback denominations between backend `reference_data` and frontend `certPatterns.ts` / `specificationsCatalog.ts`.

#### Scenario: Direct cert verification link generation
- **WHEN** an item possesses a known grading service and certification number
- **THEN** both backend and frontend deterministically generate the official verification deep-link URL without third-party API lookups

#### Scenario: Client-side barcode decoding without AI
- **WHEN** a user scans or uploads a slab with a machine-readable barcode or DataMatrix encoding a cert number
- **THEN** the parser extracts the grading service and certification number deterministically with zero Vision AI invocations

#### Scenario: NGC hyphenated cert preserved in frontend verification URL
- **WHEN** `buildCertVerificationUrl("NGC", "6023912-001")` is called on the frontend
- **THEN** the hyphen is preserved and URL-encoded (`6023912-001`), matching backend `build_cert_verification_url`

#### Scenario: Frontend and backend cert URLs and catalogs match
- **WHEN** a user verifies `PCGS_BANKNOTE`, `CAC`, `ANACS`, `ICG`, `SGC`, or `TAG` certs or views Goldback denominations
- **THEN** frontend `certPatterns.ts` and `specificationsCatalog.ts` match backend `cert_patterns.py`, `grading.py` (`UC`/`FSB`), and `reference_catalog.py` (`1/4`, `1/2`, `2` Goldbacks)

### Requirement: Tiered periodic catalog synchronization
The system SHALL use UTC `timezone.now().date()` for daily FX, EOD GSR, and daily local pricing sync keys, validate non-2xx HTTP responses with retries and size caps, record per-source `ReferenceSyncLog` audit entries, enforce tenant-isolation so workspace BYOK quotes never leak into deployment-wide tables, and invalidate reference and pricing match caches without blocking Redis `KEYS`.

#### Scenario: Weekly static catalog update
- **WHEN** the weekly scheduled sync task executes
- **THEN** the system upserts curated reference fixtures and free public catalog indexes into static tables and records a `ReferenceSyncLog` audit entry

#### Scenario: Daily baselines and population update
- **WHEN** the daily scheduled sync task executes
- **THEN** the system refreshes fiat FX rates, archives EOD historical spot and GSR baselines, indexes newly released sets, and rolls up cached grading population counts

#### Scenario: Daily local pricing sync updates LocalPriceEntry
- **WHEN** the daily local pricing sync task executes
- **THEN** the system syncs open and configured internet pricing feeds into `LocalPriceEntry` while keeping workspace BYOK quotes strictly tenant-isolated

#### Scenario: Hourly volatile benchmark rollup and upstream fault tolerance
- **WHEN** the hourly sync task executes and an upstream network call times out or fails schema validation
- **THEN** the system logs the failure in `ReferenceSyncLog`, retains previously persisted valid static and pricing records without data loss, and serves lookups cleanly from local DB and Redis cache

#### Scenario: Daily FX sync uses UTC date consistently
- **WHEN** `run_daily_reference_sync` executes on a host in a non-UTC timezone
- **THEN** `ref_key` and `as_of_date` use `timezone.now().date()` consistently with `as_of_timestamp`

#### Scenario: Cache invalidation avoids blocking KEYS command
- **WHEN** `run_weekly_static_sync` or `run_daily_local_pricing_sync` invalidates `ref:match:*` or `ref:price:*` entries
- **THEN** it increments a versioned namespace key or uses `delete_pattern` instead of calling blocking `cache.keys()`

### Requirement: Historical spot baselines, multi-currency FX, and hobby glossary
The system SHALL store daily fiat FX rates, daily EOD historical spot and GSR baselines, a canonical collector abbreviation/glossary dictionary, and non-advisory bullion tax reporting reference thresholds for offline lookup and normalization.

#### Scenario: Normalize foreign currency amount via cached FX rates
- **WHEN** a valuation comp or item record requires converting `EUR`, `GBP`, `CAD`, `MXN`, `AUD`, `CHF`, or `JPY` to `USD`
- **THEN** the system resolves the rate locally from `StaticMarketBaseline` (or Redis cache) without issuing a per-request external API call

#### Scenario: Expand hobby jargon and abbreviations locally
- **WHEN** a user or OCR normalizer queries a collector abbreviation such as `OGH`, `DMPL`, `VAM`, `EPQ`, `RPA`, `SSP`, or `SIR`
- **THEN** the system returns its canonical name, domain category, and plain-English explanation from the static glossary dictionary

### Requirement: Reference API rate limiting and input validation
The system SHALL enforce rate limits and input length/numeric bounds on all `/api/v1/reference/*` endpoints and sanitize `/sync-status` error details.

#### Scenario: Non-finite grading ROI input rejected
- **WHEN** a client requests `/api/v1/reference/grading-roi?raw_value=nan&graded_value=100`
- **THEN** the endpoint rejects the request with HTTP `422` instead of raising `InvalidOperation` (`500`)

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

### Requirement: Expanded US and world CORE identify corpus
The system SHALL maintain date/mint (or year where mint-invariant) static rows for remaining US CORE series beyond the classic silver set—including Lincoln Memorial/Shield cents, Jefferson nickels, Indian Head cents, Barber denominations, major Seated types, Eisenhower/Susan B. Anthony/Sacagawea/Presidential dollars, State and America the Beautiful quarters, and American Gold Eagle years—and SHALL maintain world CORE packs for Maple Leaf, Libertad, Krugerrand, Britannia, and Philharmonic bullion years plus major Canadian, UK, and Mexican circulating identities.

#### Scenario: Memorial cent date/mint resolves offline
- **WHEN** OCR or hints identify a 1960-D Lincoln Memorial Cent
- **THEN** local static match returns series, composition era, and physical specs without Vision AI

#### Scenario: Maple Leaf year resolves offline
- **WHEN** extracted text identifies a Canadian Silver Maple Leaf by year
- **THEN** the catalog returns country, metal, weight, purity, and series from static packs with zero AI tokens

### Requirement: Flagship trading-card checklists in static corpus
The system SHALL upsert full card-number rows (not set-index stubs alone) for configured flagship sets from public catalog APIs during weekly/static sync, storing identity fields only and SHALL NOT store TCG price grids in static tables.

#### Scenario: Pokémon Base Set card resolves by number
- **WHEN** local matching sees set code/base1 and card number 4
- **THEN** StaticCardSpec supplies the card name offline without Vision AI

### Requirement: Global collection learning cache
The system SHALL maintain a deployment-wide learning cache for set checklists and item→set membership, keyed by canonical set identity and item fingerprints. Rows SHALL hold only factual fields plus confidence and provenance timestamps, and SHALL NOT store vault, user, item, photo, price, or holdings data.

#### Scenario: Same set identity hits across vaults
- **WHEN** vault B requests a set checklist already learned and cached from a prior BYOK learning with the same canonical set key
- **THEN** vault B receives the factual checklist from the global cache and no AI call is made

#### Scenario: Cache row has no vault provenance
- **WHEN** a learning row is written after a BYOK completeness learning call
- **THEN** the stored row omits workspace, user, item, photo, price, and holdings fields

### Requirement: Dual-key lookup prefers the fastest hit
Lookups SHALL check both set-level checklist keys and item→set membership keys and SHALL use the first validating hit. A membership hit that names a set SHALL load that set’s checklist from static packs or the set-level cache without a second AI call.

#### Scenario: Item fingerprint resolves set then checklist
- **WHEN** an item fingerprint matches a cached membership linking to set S and S has a cached or static checklist
- **THEN** the system returns membership and checklist without calling AI

### Requirement: Full US Mint 1792 to present date and mint-mark corpus
The system SHALL include date/mint-mark static reference packs covering early US copper/nickel/silver (1793–1915), Pre-1933 US Gold ($1–$20 including C/D/O/CC mint marks), Classic and Modern Commemoratives, American Women Quarters (2022–2025), 2026 Semiquincentennial Quarters, American Innovation $1, Platinum/Palladium Eagles, and 2021+ Morgan/Peace Dollars.

#### Scenario: Resolving an early US or Pre-1933 gold coin offline
- **WHEN** `match_static_reference` is queried for an 1854-D $3 Gold Indian Princess, 1909-S Indian Head Cent, or 1877-CC Seated Quarter
- **THEN** the catalog resolves denomination, composition, gross weight, fine metal weight (AGW/ASW), diameter, and valid mint marks locally without AI calls

#### Scenario: Resolving 2022-2026 modern US series offline
- **WHEN** `match_static_reference` is queried for a 2024 American Women Quarter, 2026 Semiquincentennial Quarter, or 2023 American Innovation $1
- **THEN** the catalog resolves series, year, composition, and weight locally without AI calls

### Requirement: Fractional metal manufacturers and sovereign fractional offerings
The system SHALL catalog major private fractional metal manufacturers (Valcambi CombiBar, PAMP Multigram, Geiger Square, Monarch, Scottsdale, Sunshine, GSM, Pyromet, Karatbars, and novelty micro-gold) and sovereign fractionals (gram-based Chinese Pandas, Perth Mint, Austrian Philharmonics, 2008 Gold Buffalos, and US Platinum/Palladium Eagles).

#### Scenario: Distinguishing gram-denominated vs troy-oz Chinese Pandas
- **WHEN** `match_static_reference` or fractional normalization evaluates a Chinese Gold or Silver Panda by year
- **THEN** pre-2016 issues resolve to troy-ounce weights (1/20–1 oz) and 2016+ issues resolve to exact gram weights (1 g, 3 g, 8 g, 15 g, 30 g)

#### Scenario: Differentiating breakaway CombiBars and novelty micro-gold
- **WHEN** an item matches a Valcambi CombiBar sheet vs. a snapped 1 g piece vs. a novelty 1/1000 ozt micro-gold round
- **THEN** the system assigns distinct manufacturer/offering keys and premium tiers rather than treating all fractional pieces identically

### Requirement: US Silver Proof Sets (1992-2018 vs 2019+), OGP, and World LMU/Sovereign bullion
The system SHALL distinguish 1992–2018 90% silver US Proof Sets from 2019+ .999 fine silver Proof Sets, model Original Government Packaging (OGP) premiums, and catalog World LMU/Sovereign gold and pre-1965 world constitutional silver.

#### Scenario: Computing fine silver weight for 2019+ vs pre-2019 US Silver Proof Sets
- **WHEN** an item is identified as a 2015 vs. 2021 US Mint Silver Proof Set coin (dime, quarter, half dollar)
- **THEN** the 2015 coin resolves to 0.900 purity and the 2021 coin resolves to 0.999 purity with exact fine troy-ounce calculation

#### Scenario: Resolving World LMU or Sovereign Gold offline
- **WHEN** `match_static_reference` is queried for a British Gold Sovereign, Swiss 20 Francs Vreneli, or Mexican 50 Pesos
- **THEN** the catalog resolves exact gross weight, purity, and AGW (`0.2354`, `0.1867`, `1.2057` ozt) locally

### Requirement: Public CDN-cacheable immutable corpus and delta-sync endpoints
The server SHALL expose public, non-PII static corpus endpoints compatible with both Django and Vercel/R2 `api-ts/`:
- `GET /api/corpus/manifest.json` (`ETag`, `304 Not Modified`, `Cache-Control: public, max-age=300`)
- `GET /api/corpus/chunks/{name}.{sha256}.json` (allowlisted, immutable `max-age=31536000`)
- `GET /api/corpus/sqlite/{version}.sqlite.gz` (immutable compressed relational SQLite DB)
- `GET /api/corpus/deltas/{from}..{to}.json` (incremental upsert/delete patch)

#### Scenario: ETag returns 304 when manifest unchanged
- **WHEN** a client sends `GET /api/corpus/manifest.json` with a matching `If-None-Match` ETag
- **THEN** the server responds `304 Not Modified` with an empty body

#### Scenario: Invalid chunk or traversal rejected
- **WHEN** a client requests `/api/corpus/chunks/../../etc/passwd.json`
- **THEN** the server rejects the request with HTTP 404

#### Scenario: Delta patch updates client incrementally
- **WHEN** a client on bundle version `2026.12.01` fetches `/api/corpus/deltas/2026.12.01..2026.12.24.json`
- **THEN** it receives only changed/deleted rows and verifies the patch SHA-256 before updating its local store
