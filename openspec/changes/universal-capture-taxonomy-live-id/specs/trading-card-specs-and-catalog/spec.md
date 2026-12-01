# Spec Delta

## ADDED Requirements

### Requirement: Frack card as Trading Cards taxonomy branch
The system SHALL treat Frack cards (collector cards embedding fractional precious metal such as a grain of gold or silver, often as a small round or bar insert) as a first-class branch under Trading Cards / Frack, distinct from standard trading-card franchises, while retaining metal weight/purity attributes when known.

#### Scenario: Frack identified separately from TCG
- **WHEN** Vision or intake classifies an item as a Frack card
- **THEN** the suggested taxonomy path is under `Trading Cards / Frack` and metal attributes may be populated without requiring a sports/TCG franchise path

#### Scenario: Frack cutout uses card shape
- **WHEN** a Frack card photo is uploaded with clean cutout
- **THEN** processing uses rectangular card isolation (full outer face including metal window), not circular coin-only dual-split

### Requirement: Trading hierarchy depth for sports and TCG
Trading card taxonomy under `Trading Cards / Trading` SHALL support sport or franchise children and further logical descendants (team/set/year as applicable) for search and reporting.

#### Scenario: Baseball card deep path
- **WHEN** a baseball card is identified with team and year
- **THEN** the suggested path includes Trading → Baseball (or Sport) → team → year segments consistent with the seeded tree
