# Spec Delta

## ADDED Requirements

### Requirement: Coin in a 2x2 sorts under Flip-2x2
A circulating coin recorded as housed in a 2x2 SHALL sort under `Coins / Flip-2x2` while its category remains `COIN`.

#### Scenario: 1979 cent filed under the flip path
- **WHEN** auto-sort runs on a `COIN` whose title is a 1979 Lincoln Memorial cent and whose notes or holder record say it is in a 2x2
- **THEN** the taxonomy path is under `Coins / Flip-2x2` and the category stays `COIN`

#### Scenario: Loose cent without a flip stays with its country
- **WHEN** auto-sort runs on a Lincoln cent with no 2x2 holder record
- **THEN** the path is not forced under `Coins / Flip-2x2`
