# vault-data-uplift Specification

## Purpose

Keeps vault data fresh and complete by continuously enriching items from static knowledge and global learnings without AI, refreshing open-market melt from hourly spot, and never leaving stale deterministic data unaddressed.

## Requirements

### Requirement: Weekly non-AI vault uplift rotation
The system SHALL run a scheduled uplift batch when the metals market is closed that processes a rotating slice of vaults so that every active vault is uplifted approximately once per seven days. The uplift loop SHALL use only static collection/reference packs, the global learning cache, and other deterministic non-AI sources. The uplift loop SHALL NOT call Vision AI or other multimodal AI providers.

#### Scenario: Nightly slice advances the week
- **WHEN** the closed-market uplift job runs
- **THEN** it uplifts the next unpaid-slice of vaults for that week and does not invoke AI providers

#### Scenario: Full week covers all active vaults
- **WHEN** seven nightly rotations complete under normal scheduling
- **THEN** each active vault has been selected for uplift at least once in that cycle

### Requirement: Uplift fills identity, specs, and set membership gaps
During uplift, the system SHALL fill empty or `AUTO`-provenance enrichable identity and specification fields, and set-membership attributes, from static packs and global learnings when a confident deterministic match exists.

#### Scenario: Missing mint mark filled from static match
- **WHEN** an owned coin matches a static or learned date/mint identity and `mint_mark` is empty or `AUTO`
- **THEN** uplift writes the canonical mint mark with non-USER provenance

### Requirement: Near-canonical USER text may be normalized
When a USER-entered identity string is a near match to the canonical static or learned fact for the same item identity (same year/mint/denomination or set+number), the system SHALL replace the USER string with the canonical form for uniformity. Hard locks on certified grades and explicitly locked market prices SHALL NOT be overwritten by this rule.

#### Scenario: Close title normalized
- **WHEN** a USER title is a minor wording variant of the canonical title for the same date/mint identity
- **THEN** uplift replaces it with the canonical title

#### Scenario: Locked market price preserved
- **WHEN** `market_value_unit` has USER lock provenance
- **THEN** uplift does not overwrite that price under the near-match rule

### Requirement: Evidence and cost gaps are flagged not invented
Uplift SHALL flag missing required photos/evidence and missing cost basis for reports; it SHALL NOT invent photo bytes or purchase prices.

#### Scenario: Missing reverse flagged
- **WHEN** an item lacks a reverse/back photo required by intake norms
- **THEN** uplift records or surfaces an evidence gap without fabricating an image

### Requirement: Stale deterministic data must be refreshed
The system SHALL NOT leave enrichable deterministic fields or non-AI market/melt quotes stale when a proper refresh method exists. During uplift or when staleness is detected, the system SHALL refresh via spot/melt math, cached/static quotes, and deterministic multi-source appraisal paths that do not call multimodal AI.

#### Scenario: Stale melt refreshed from spot and weight
- **WHEN** an item has a known fine weight and stored melt is older than the staleness threshold while a current spot is available
- **THEN** the system recomputes melt from current spot and does not leave the stale melt value

### Requirement: Hourly spot and melt while the market is open
While the metals market is open, the system SHALL refresh spot prices on an hourly cadence and recompute melt for items with known positive fine weight. Spot/melt open-market refresh SHALL NOT wait for the weekly uplift slice.

#### Scenario: Open-market hourly spot
- **WHEN** the market is open and the hourly spot job runs
- **THEN** workspace melt values that depend on that spot are updated from the new spot

#### Scenario: Closed market defers open-hours spot cadence
- **WHEN** the market is closed
- **THEN** the open-hours hourly spot cadence does not apply; closed-market uplift and other closed-window jobs may still run
