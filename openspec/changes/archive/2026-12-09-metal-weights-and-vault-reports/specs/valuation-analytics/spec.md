# Spec Delta

## ADDED Requirements

### Requirement: Missing metal weight is not a zero melt
When a gold, silver, platinum, palladium, or copper item has no positive fine weight, the system SHALL mark its melt incomplete. It SHALL NOT present a melt of zero as the item's metal value in vault totals, market floor, or metal ounce totals.

#### Scenario: Silver round has no weight
- **WHEN** a silver round has a fine weight of zero and spot silver is available
- **THEN** vault melt totals skip that round and the item shows that its melt is incomplete

### Requirement: Melt uses fine weight across the full range
The system SHALL compute melt as live spot per troy ounce times fine troy ounces times quantity for weights from 0.0005 troy ounces through 1 kilogram and heavier.

#### Scenario: Fractional gold still has a melt
- **WHEN** spot gold is available and an item has 0.0005 fine troy ounces of gold
- **THEN** the item melt is spot times 0.0005 and is greater than zero
