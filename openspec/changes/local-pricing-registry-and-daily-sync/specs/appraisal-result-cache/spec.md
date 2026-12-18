# Spec Delta

## MODIFIED Requirements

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
