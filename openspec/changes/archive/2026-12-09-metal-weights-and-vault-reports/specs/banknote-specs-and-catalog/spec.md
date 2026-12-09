# Spec Delta

## ADDED Requirements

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
