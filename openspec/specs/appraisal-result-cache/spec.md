# appraisal-result-cache Specification

## Purpose

Reuses a prior AI appraisal and an exact-photo raw grade inside one vault so a repeat appraisal does not send the same photos and prompt again.

## Requirements

### Requirement: Workspace market-appraisal cache
The system SHALL cache a successful AI appraisal payload per workspace, keyed by canonical item identity, valuation mode, and the spot prices used. The cache key SHALL derive from the same canonical identity grammar as `local_pricing`—normalizing `COIN`/`FLIPPER` equivalence, canonical `series`, `grade_bucket`, and post-guardrail `fine_troy_oz`—so duplicate items with minor phrasing or holder differences hit the same entry. A hit within seven days SHALL be used only when each metal spot that affected the quote is still within 1% of the stored spot. A hit SHALL replace only the AI provider call.

#### Scenario: Same coin and stable spot skips the AI call
- **WHEN** the same vault appraises an item with the same identity and valuation mode within seven days and spot has moved less than 1%
- **THEN** the system reuses the cached AI payload and makes no AI provider request

#### Scenario: Spot move beyond 1% misses
- **WHEN** the stored gold or silver spot differs by more than 1% from the current spot
- **THEN** the market cache misses and the system may call the AI provider

#### Scenario: Another vault cannot read the payload
- **WHEN** vault B appraises an item with the same public identity as a cached row in vault A
- **THEN** vault B does not receive vault A's cached AI text or photos

#### Scenario: Duplicate coin phrasing or flip category shares cache key
- **WHEN** two items in the same vault represent the same coin (one stored as `COIN` and one as `FLIPPER`, or with minor title variations normalized to the same canonical identity and `grade_bucket`)
- **THEN** `canonical_cache_key` produces the exact same digest for both items

### Requirement: Exact photo-grade cache
The system SHALL cache raw grade, range, rationale, raw condition, and grading upside for 90 days, keyed by the workspace and the exact SHA-256 of the normalized photo bytes. A perceptual near-match SHALL NOT hit. The cache SHALL NOT overwrite a certified grade or a `USER`-locked estimated grade.

#### Scenario: Identical normalized bytes reuse the grade
- **WHEN** a later appraisal in the same vault prepares the same normalized photo bytes
- **THEN** the system returns the stored grade, range, and rationale without an AI provider call

#### Scenario: Similar but not identical photos miss
- **WHEN** the photo bytes differ but the perceptual hash is within a small Hamming distance
- **THEN** the photo-grade cache misses

#### Scenario: User lock wins over the cache
- **WHEN** `estimated_grade` provenance is `USER`
- **THEN** the system keeps the user grade and does not replace it from the cache

### Requirement: Failed AI responses are not cached
The system SHALL NOT store a payload when the provider returns HTTP 429, an empty parse, or a result below the identification confidence floor.

#### Scenario: Quota failure is not reused
- **WHEN** the AI provider returns HTTP 429
- **THEN** no appraisal or photo-grade cache row is written for that attempt
