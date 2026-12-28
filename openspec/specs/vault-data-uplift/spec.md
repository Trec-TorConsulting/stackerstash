# vault-data-uplift Specification

## Purpose

Keeps vault data fresh and complete by continuously enriching items from static knowledge and global learnings without AI, refreshing open-market melt from hourly spot, and never leaving stale deterministic data unaddressed.

## Requirements

### Requirement: Weekly non-AI vault uplift rotation
The system SHALL run an hourly non-AI delta propagation job and a daily post-sync vault review job scheduled after the daily baseline and local pricing syncs (`04:15 UTC` or later) so active vaults receive knowledge-base, static specification, learning, and local pricing updates within one day without waiting for a seven-day rotation. Both jobs SHALL use only static collection/reference packs, the global learning cache, `LocalPriceEntry`, and other deterministic non-AI sources, and SHALL NOT call Vision AI or other multimodal AI providers.

#### Scenario: Nightly slice advances the week
- **WHEN** the daily post-sync vault review job runs after `04:15 UTC`
- **THEN** it reviews active vaults using updated static packs, global learnings, and `LocalPriceEntry` data without invoking AI providers

#### Scenario: Full week covers all active vaults
- **WHEN** seven daily post-sync cycles complete under normal scheduling
- **THEN** every active vault has been reviewed daily (and at least once per week) with zero AI provider invocations

#### Scenario: Daily post-sync review runs after pricing and baseline syncs
- **WHEN** the daily vault review task runs after the `04:00 UTC` baseline and `04:15 UTC` local pricing syncs complete
- **THEN** it reviews active vaults using updated static packs, global learnings, and `LocalPriceEntry` data without invoking AI providers

#### Scenario: Hourly check propagates newly synced knowledge without AI
- **WHEN** the hourly delta job detects a newer knowledge-base, static catalog, learning, or local pricing revision than a workspace's last synced version
- **THEN** it deterministically updates affected items in that workspace and does not invoke AI providers

### Requirement: Uplift fills identity, specs, and set membership gaps
During vault review and delta propagation, the system SHALL hydrate empty or non-`USER` enrichable identity, specification, guardrail, and set-membership fields from static packs, static reference catalogs, and global learnings when a confident deterministic match exists, while strictly respecting whole-item locks (`is_locked`), field-level `USER` provenance locks, and `sort_override`.

#### Scenario: Missing mint mark filled from static match
- **WHEN** an unlocked owned coin matches a static or learned date/mint identity and `mint_mark` is empty or `AUTO`
- **THEN** uplift writes the canonical mint mark with non-`USER` provenance

#### Scenario: Missing mint mark and mintage filled from static match on unlocked item
- **WHEN** an unlocked coin matches a static or learned date/mint identity and `mint_mark` or `mintage` is empty or non-`USER`
- **THEN** vault review writes the canonical field values with non-`USER` provenance

#### Scenario: Field with USER provenance is preserved during uplift
- **WHEN** a specific field has `specs_provenance` equal to `"USER"` on an otherwise unlocked item
- **THEN** vault review leaves that field unchanged while still filling other empty non-`USER` fields

### Requirement: Near-canonical USER text may be normalized
When a `USER`-entered identity string on an unlocked item is a near match to the canonical static or learned fact for the same item identity (same year/mint/denomination or set+number), the system SHALL normalize the `USER` string to the canonical form for uniformity only when neither `CollectionItem.is_locked` nor `specs_provenance["title"] == "USER"` is set. Hard locks on whole items, `USER`-locked titles, certified grades, and explicitly locked market prices SHALL NOT be overwritten by this rule.

#### Scenario: Close title normalized
- **WHEN** an unlocked item has a `USER` title that is a minor wording variant of the canonical title for the same date/mint identity and neither `is_locked` nor `specs_provenance["title"] == "USER"` is set
- **THEN** uplift replaces it with the canonical title

#### Scenario: Whole-item lock or USER title lock prevents canonical rewrite
- **WHEN** `CollectionItem.is_locked` is `true` or `specs_provenance["title"] == "USER"`
- **THEN** vault review does not overwrite the item's title under the near-match rule

#### Scenario: Locked market price preserved
- **WHEN** `market_value_unit` has `USER` lock provenance or `CollectionItem.is_locked` is `true`
- **THEN** vault review does not overwrite `market_value_unit`

### Requirement: Evidence and cost gaps are flagged not invented
Uplift SHALL flag missing required photos/evidence and missing cost basis for reports; it SHALL NOT invent photo bytes or purchase prices.

#### Scenario: Missing reverse flagged
- **WHEN** an item lacks a reverse/back photo required by intake norms
- **THEN** uplift records or surfaces an evidence gap without fabricating an image

### Requirement: Stale deterministic data must be refreshed
The system SHALL NOT leave enrichable deterministic fields or non-AI market/melt quotes stale when a proper refresh method exists. During hourly delta propagation and daily post-sync vault reviews, the system SHALL refresh stale items via spot/melt math, `LocalPriceEntry` lookups, cached/static quotes, and deterministic multi-source appraisal paths that do not call multimodal AI, while preserving whole-item locks and `USER`-locked market values.

#### Scenario: Stale melt refreshed from spot and weight
- **WHEN** an item has a known fine weight and stored melt is older than the staleness threshold while a current spot is available
- **THEN** the system recomputes melt from current spot and does not leave the stale melt value

#### Scenario: Fresh daily local pricing propagates to unlocked items
- **WHEN** daily local pricing sync updates `LocalPriceEntry` for a canonical identity held by an unlocked item
- **THEN** the post-sync vault review refreshes that item's deterministic valuation from the updated registry without calling AI

### Requirement: Hourly spot and melt while the market is open
While the metals market is open, the system SHALL refresh spot prices on an hourly cadence and recompute melt for items with known positive fine weight. Spot/melt open-market refresh SHALL NOT wait for the weekly uplift slice.

#### Scenario: Open-market hourly spot
- **WHEN** the market is open and the hourly spot job runs
- **THEN** workspace melt values that depend on that spot are updated from the new spot

#### Scenario: Closed market defers open-hours spot cadence
- **WHEN** the market is closed
- **THEN** the open-hours hourly spot cadence does not apply; closed-market uplift and other closed-window jobs may still run

### Requirement: Knowledge base and pricing change detection triggers vault scans
The system SHALL maintain a deterministic revision watermark across static reference packs, static specs, global collection learnings, and `LocalPriceEntry`, and compare it hourly against each active workspace's synced revision so only workspaces behind the current revision are scanned for delta updates.

#### Scenario: No changes skips unnecessary delta scan
- **WHEN** the hourly delta task runs and a workspace's synced revision already matches the current knowledge-base and pricing revision
- **THEN** the task skips scanning that workspace's items

#### Scenario: Reference sync advances revision and triggers workspace scan
- **WHEN** a weekly static sync, daily local pricing sync, or global learning update completes and advances the current revision
- **THEN** the next hourly delta check detects the mismatch and scans outdated workspaces to propagate updates

### Requirement: Whole-item lock freeze with live spot melt exception
When `CollectionItem.is_locked` is `true`, automated uplift, hydration, guardrail, taxonomy, pricing, and image cleanup jobs SHALL leave the item's specifications, title, grade, market value, taxonomy, and photos unchanged, while still permitting live spot melt recomputation when fine metal weight is positive.

#### Scenario: Locked item preserves curated specs and market value
- **WHEN** a scheduled vault review encounters an item with `is_locked = true`
- **THEN** the item's specs, title, grade, market value, taxonomy, and photos remain untouched

#### Scenario: Locked bullion item still tracks live spot melt
- **WHEN** a locked bullion item has a positive fine metal weight and spot prices update
- **THEN** live spot melt recomputation updates `melt_value_unit` without altering `market_value_unit` or any locked specification field

### Requirement: In-Memory Reference Snapshots and Scheduled Pop Sync
`match_static_reference()` SHALL serve database matches from a version-keyed in-memory snapshot, `create_item` SHALL run deterministic corpus enrichment immediately before save, and `sync_cert_populations_task` SHALL run daily via Celery Beat.

#### Scenario: Warm matcher avoids full-table scans
- **WHEN** `match_static_reference()` runs repeatedly at the same `ref:match:version`
- **THEN** numismatic, banknote, and card candidates are scored from memory without full-table ORM iteration

#### Scenario: Newly saved item receives corpus fields immediately
- **WHEN** a user creates an item via `create_item`
- **THEN** `enrich_item_from_new_corpus_fields()` populates applicable survival, refiner, physical auth, star-note, and card fields prior to save

### Requirement: Inverted Token Index for Static Numismatic Matching
`match_static_reference()` SHALL index its version-keyed numismatic snapshot using token and series-anchor posting lists, precompiled keyword regexes, and O(1) year range pre-filtering while preserving deterministic match parity.

#### Scenario: Cold-cache matching stays fast across 9,000+ specs
- **WHEN** 300 distinct numismatic, refiner, and world queries run against the warmed snapshot without Redis match cache hits
- **THEN** matching completes in under 2 seconds and resolves identical canonical keys
