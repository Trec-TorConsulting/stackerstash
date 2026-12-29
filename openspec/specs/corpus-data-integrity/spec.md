# corpus-data-integrity Specification

## Purpose

Keeps fabricated and retracted facts out of the static knowledge base and out of every place those facts were copied.

## Requirements

### Requirement: Fabricated records are excluded from the corpus
The published corpus SHALL NOT contain records whose mintage, survival, serial range, card identity, catalog number, dimensions or marker position were produced by a formula, template or placeholder. Each withdrawn record SHALL be listed in a retraction ledger with its former key and values.

#### Scenario: Formula mintage is withdrawn
- **WHEN** the corpus is built after the purge
- **THEN** no record carries a generator-derived mintage, and the 1916 Standing Liberty quarter resolves to 52,000 or to no value

#### Scenario: Impossible issue is absent
- **WHEN** a lookup asks for an 1850-CC double eagle or a 1.5 oz silver Philharmonic
- **THEN** no record is returned

#### Scenario: Placeholder cards are absent
- **WHEN** a card pack is built
- **THEN** it contains no placeholder names, generated card numbers or sets that were never issued

#### Scenario: Generic overlays are absent
- **WHEN** overlay bundles are built
- **THEN** no overlay uses formula-derived or shared placeholder coordinates, and the web and mobile bundles are identical

### Requirement: Unsourced estimates are cleared
Survival estimates derived from fixed ratios and key-date tiers derived only from mintage thresholds SHALL be cleared from retained records. Explicitly curated key-date flags SHALL be kept.

#### Scenario: Ratio survival removed
- **WHEN** a retained coin record has a survival estimate computed from an era ratio
- **THEN** the estimate is empty after the purge

#### Scenario: Curated flag kept
- **WHEN** a retained record such as the 1893-S Morgan dollar has an explicitly curated key-date flag
- **THEN** the flag remains

### Requirement: Confirmed errors are corrected
Every factual error confirmed in the December 2026 audit SHALL be recorded in a corrections list and either corrected from a cited source or cleared. The build SHALL fail if a known wrong value reappears.

#### Scenario: Wrong mintage corrected
- **WHEN** the 1949-S Roosevelt dime record is built
- **THEN** its mintage is 13,510,000 or empty, and never 1,351

#### Scenario: Regression blocked
- **WHEN** a record reintroduces a value on the corrections list
- **THEN** the build fails and names the record

### Requirement: Retracted records leave the serving stores
Seeding SHALL remove or overwrite every serving-store record and copied field that came from a retracted record, including values filled into otherwise valid records. Records owned by live sync feeds SHALL be left alone.

#### Scenario: Prune on seed
- **WHEN** seeding runs against a database holding retracted coin, banknote and card records
- **THEN** those records are no longer served and the sync log reports the number removed

#### Scenario: Copied mintage cleared
- **WHEN** a valid record received its mintage from a retracted record
- **THEN** seeding clears that mintage

#### Scenario: Live rows kept
- **WHEN** a card record came from a live catalog feed
- **THEN** pruning leaves it unchanged

### Requirement: Caches and offline bundles drop retracted data
Publishing a retraction SHALL invalidate match, identification and appraisal caches built on the earlier corpus, and SHALL publish a new bundle version so clients replace their stored copy.

#### Scenario: Stale cached identification
- **WHEN** a cached identification was produced before the retraction
- **THEN** the next identical scan is recomputed

#### Scenario: Client refresh
- **WHEN** a web client holds the earlier bundle and reconnects
- **THEN** it replaces the stored chunks with the new version

### Requirement: Retracted values are repaired on items
The system SHALL provide an idempotent repair operation with a dry-run mode that clears or replaces item fields copied from retracted records. It SHALL act only on fields with corpus provenance whose value equals the retracted value, and SHALL NOT modify user-authored fields or locked items.

#### Scenario: Copied value cleared
- **WHEN** an unlocked item has a corpus-sourced mintage equal to a retracted value and no replacement exists
- **THEN** the mintage and its provenance entry are cleared

#### Scenario: Copied value replaced
- **WHEN** a verified replacement exists for that field
- **THEN** the item receives the replacement with corpus provenance

#### Scenario: User value preserved
- **WHEN** the same value has `USER` provenance
- **THEN** the value is unchanged

#### Scenario: Locked item preserved
- **WHEN** the item is locked
- **THEN** the item is unchanged and the repair report lists it

#### Scenario: Dry run
- **WHEN** the repair runs in dry-run mode
- **THEN** it reports affected items and fields and writes nothing

### Requirement: Repair is reversible and traceable
The repair operation SHALL record the prior value of each changed field so that a run can be rolled back, and SHALL report counts per workspace and field.

#### Scenario: Rollback
- **WHEN** an operator rolls back a repair run
- **THEN** fields still holding the repaired value return to their prior value

### Requirement: Derived checklists drop retracted entries
Set checklists derived from retracted records SHALL be rebuilt or removed, and completion reports SHALL NOT count retracted entries as missing.

#### Scenario: Generated card set
- **WHEN** a checklist was derived from generated card records
- **THEN** after the purge that checklist is removed or contains only retained records
