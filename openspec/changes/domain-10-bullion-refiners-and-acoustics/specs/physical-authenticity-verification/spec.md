## ADDED Requirements

### Requirement: Expanded Acoustic Ping Reference Profiles
`backend/apps/catalog/reference_data/authentication.py` SHALL provide physical weight, diameter, thickness, specific gravity, and acoustic ping Hz target profiles for major sovereign gold, silver, and platinum bullion coins and rounds.

#### Scenario: Physical auth lookup returns acoustic ping frequency
- **WHEN** `get_physical_profile_for_item()` is called for a major sovereign bullion coin or round
- **THEN** it returns physical tolerance specs along with `f1_hz` resonant frequency target
