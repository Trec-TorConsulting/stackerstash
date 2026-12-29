# item-reference-hydration Specification

## Purpose
Ensures Stacker Stash persists every factual attribute it already has or can obtain about a collection item onto that item, so collectors and dealers get a thorough one-stop record without re-looking up the same facts.

## Requirements

### Requirement: Persist all available factual enrichment on the item
The system SHALL write factual identification and specification attributes onto the saved `CollectionItem` whenever they are available from local static reference, transition-year rules, certification/catalog providers, or deterministic paper/serial analyzers (never AI-inferred catalog facts), filling empty or non-USER fields and recording field-level `specs_provenance`.

#### Scenario: Static match facts survive save
- **WHEN** identification matches a local reference entry that includes mintage, composition, diameter, and key-date flag
- **THEN** after the item is created or updated from that candidate, those fields are stored on the item with non-USER provenance (for example `STATIC` or `STATIC_REFERENCE`)

#### Scenario: USER edits are never overwritten by hydration
- **WHEN** a field already has `specs_provenance` of `USER`
- **THEN** hydration and appraisal merge leave that field unchanged

### Requirement: Thoroughness across covered categories
The system SHALL apply the same persist-what-we-know rule to coins, bullion, paper/Goldbacks, cards, and slabs within product scope—using category-appropriate fields (numismatic specs, banknote catalog/serial tags, card set/rarity/external ids)—so an item detail view is as complete as available sources allow.

#### Scenario: Paper item stores catalog and serial intelligence
- **WHEN** a paper item is saved or appraised with a detectable Friedberg/Pick number or fancy serial classification
- **THEN** those values are persisted on the item (dedicated fields or documented attributes) and returned to clients

#### Scenario: Card item stores set identity and external ids when known
- **WHEN** appraisal or local card reference resolves set name/code, number, rarity, or external catalog ids
- **THEN** empty card attributes and `catalog_numbers` entries are filled and returned on the item

### Requirement: Workspace backfill for existing inventory
The system SHALL provide a workspace-scoped re-hydration operation that fills empty non-USER factual fields on existing items from local reference (and optionally configured BYOK providers) without changing USER-authored values, and reports counts of items/fields updated.

#### Scenario: Backfill fills empty mintage from local corpus
- **WHEN** a workspace runs re-hydration and an owned coin has year, mint mark, and series matching a local mintage row but empty `mintage`
- **THEN** `mintage` is populated with STATIC provenance and the operation summary includes at least one field update

#### Scenario: Backfill skips USER mintage
- **WHEN** re-hydration encounters an item whose `mintage` provenance is `USER`
- **THEN** that mintage value is left unchanged

### Requirement: Surface completeness to the user
The system SHALL present hydrated factual fields on item detail (and scan review when values are known pre-save) so collectors see mintage, key-date status, physical specs, variety/error attributions, paper catalog numbers, and provenance without opening a separate reference tool.

#### Scenario: Item detail shows hydrated mintage and key-date
- **WHEN** a collector opens an item that has hydrated mintage and key-date metadata
- **THEN** the appropriate specs panel displays those values

#### Scenario: Scan review shows enrichable specs before commit
- **WHEN** identify returns a candidate with static-enriched diameter and composition
- **THEN** scan review exposes those fields for confirmation before save

### Requirement: Authoritative slab certification hydration on save, appraisal, and backfill
The system SHALL persist slab certification verification status, timestamp, source, verification URL, and non-price authority facts on `CollectionItem`, run confirmation during appraisal and backfill for unverified slabs, roll verified population figures into `StaticGradingReference`, and never overwrite `USER`-locked fields.

#### Scenario: Save persists Stage A or Stage B verification metadata
- **WHEN** a user saves a slab candidate that carries `cert_verification_status`, `cert_verification_source`, `cert_verification_url`, and authority attributes from identification
- **THEN** the saved `CollectionItem` persists those verification fields, sets `cert_verified_at`, and exposes them on item detail responses

#### Scenario: Appraisal confirms unverified manual or CSV-imported slab
- **WHEN** appraisal runs for a slab item that has a valid `grading_service` and `cert_number` and `cert_verification_status` is unset or `UNVERIFIED`
- **THEN** appraisal invokes the grading authority registry, updates verification fields and non-USER attributes on the item, and records any `NOT_FOUND` or `MISMATCH` warning

#### Scenario: Authority facts never overwrite USER-locked fields
- **WHEN** authority verification returns a title, grade, year, or specification whose corresponding item field has `specs_provenance == "USER"`
- **THEN** hydration preserves the user-authored value and records any material conflict as a `MISMATCH` warning instead of overwriting it

#### Scenario: Verified population rolls into StaticGradingReference
- **WHEN** authority verification returns a numeric population or population-higher count for a matching coin/grade reference row
- **THEN** the system updates the corresponding `StaticGradingReference` population data without replacing curated higher-authority data with empty values

#### Scenario: Workspace backfill confirms unverified slabs without blocking
- **WHEN** workspace re-hydration runs on inventory containing slabs with valid `grading_service` and `cert_number` whose verification is missing or expired
- **THEN** backfill confirms them through the authority registry respecting rate limits and `USER` locks, reporting updated item and field counts without failing the batch on individual `UNVERIFIED` or `NOT_FOUND` responses

### Requirement: Valuation and Recalibration Corpus Enrichment Parity
Both `backend/apps/valuation/services.py` and `recalibrate_vault_valuations.py` SHALL invoke `enrich_item_from_new_corpus_fields(item, save=False)` after static hydration so re-appraisals and CSV-imported items receive survival, refiner, physical auth, star-note, and card fields immediately without overwriting higher-priority provenance.

#### Scenario: Recalibration hydration populates corpus fields immediately
- **WHEN** `_apply_hydration()` runs on a bullion bar or coin item
- **THEN** `enrich_item_from_new_corpus_fields()` populates applicable `refiner_id`, `bar_dimensions_mm`, or `survival_estimate_total` fields immediately
