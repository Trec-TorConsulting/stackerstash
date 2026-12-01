# Spec Delta

## ADDED Requirements

### Requirement: Goldback and Silverback under Paper Currency
The system SHALL classify Goldbacks and Silverbacks as Paper Currency taxonomy branches (`Paper Currency / Goldback` and `Paper Currency / Silverback`), distinct from fiat World banknotes, while reusing note-oriented capture reticles and cutouts.

#### Scenario: Goldback path
- **WHEN** an item is identified as a Goldback
- **THEN** the suggested taxonomy path is under `Paper Currency / Goldback`

#### Scenario: Silverback path
- **WHEN** an item is identified as a Silverback (silver-backed note-style product)
- **THEN** the suggested taxonomy path is under `Paper Currency / Silverback`

#### Scenario: World note under Paper / World / country
- **WHEN** a fiat or world banknote has a resolved issuing country
- **THEN** the suggested path is under `Paper Currency / World / <country>` (with further denomination/series nodes when known)
