# Spec Delta

## ADDED Requirements

### Requirement: Stamped fractional weight is kept
When intake reads a stamped weight from 1/2000 troy ounce through 1 kilogram or heavier, the system SHALL save that weight and unit on the item. It SHALL NOT replace a stamped fraction with 1 troy ounce or with zero.

#### Scenario: Photo shows 1/2000 ozt
- **WHEN** identification reads a stamp of 1/2000 ozt on a gold round
- **THEN** the saved item weight is 0.0005 troy ounces of gold

### Requirement: Silverback intake fills silver weight
When identification recognizes a Silverback, the system SHALL apply the published silver weight for that denomination. It SHALL NOT apply the Goldback gold formula of denomination divided by 1000.

#### Scenario: Silverback is recognized
- **WHEN** identification recognizes a Silverback denomination that has a published silver weight
- **THEN** the candidate metal is silver and the weight is that published silver weight
