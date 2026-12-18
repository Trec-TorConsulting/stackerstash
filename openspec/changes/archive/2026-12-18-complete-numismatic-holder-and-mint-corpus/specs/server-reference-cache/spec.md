# Spec Delta: Server Reference Cache

## ADDED Requirements

### Requirement: Full US Mint 1792 to present date and mint-mark corpus
The system SHALL include date/mint-mark static reference packs covering early US copper/nickel/silver (1793–1915), Pre-1933 US Gold ($1–$20 including C/D/O/CC mint marks), Classic and Modern Commemoratives, American Women Quarters (2022–2025), 2026 Semiquincentennial Quarters, American Innovation $1, Platinum/Palladium Eagles, and 2021+ Morgan/Peace Dollars.

#### Scenario: Resolving an early US or Pre-1933 gold coin offline
- **WHEN** `match_static_reference` is queried for an 1854-D $3 Gold Indian Princess, 1909-S Indian Head Cent, or 1877-CC Seated Quarter
- **THEN** the catalog resolves denomination, composition, gross weight, fine metal weight (AGW/ASW), diameter, and valid mint marks locally without AI calls

#### Scenario: Resolving 2022-2026 modern US series offline
- **WHEN** `match_static_reference` is queried for a 2024 American Women Quarter, 2026 Semiquincentennial Quarter, or 2023 American Innovation $1
- **THEN** the catalog resolves series, year, composition, and weight locally without AI calls

### Requirement: Fractional metal manufacturers and sovereign fractional offerings
The system SHALL catalog major private fractional metal manufacturers (Valcambi CombiBar, PAMP Multigram, Geiger Square, Monarch, Scottsdale, Sunshine, GSM, Pyromet, Karatbars, and novelty micro-gold) and sovereign fractionals (gram-based Chinese Pandas, Perth Mint, Austrian Philharmonics, 2008 Gold Buffalos, and US Platinum/Palladium Eagles).

#### Scenario: Distinguishing gram-denominated vs troy-oz Chinese Pandas
- **WHEN** `match_static_reference` or fractional normalization evaluates a Chinese Gold or Silver Panda by year
- **THEN** pre-2016 issues resolve to troy-ounce weights (1/20–1 oz) and 2016+ issues resolve to exact gram weights (1 g, 3 g, 8 g, 15 g, 30 g)

#### Scenario: Differentiating breakaway CombiBars and novelty micro-gold
- **WHEN** an item matches a Valcambi CombiBar sheet vs. a snapped 1 g piece vs. a novelty 1/1000 ozt micro-gold round
- **THEN** the system assigns distinct manufacturer/offering keys and premium tiers rather than treating all fractional pieces identically

### Requirement: US Silver Proof Sets (1992-2018 vs 2019+), OGP, and World LMU/Sovereign bullion
The system SHALL distinguish 1992–2018 90% silver US Proof Sets from 2019+ .999 fine silver Proof Sets, model Original Government Packaging (OGP) premiums, and catalog World LMU/Sovereign gold and pre-1965 world constitutional silver.

#### Scenario: Computing fine silver weight for 2019+ vs pre-2019 US Silver Proof Sets
- **WHEN** an item is identified as a 2015 vs. 2021 US Mint Silver Proof Set coin (dime, quarter, half dollar)
- **THEN** the 2015 coin resolves to 0.900 purity and the 2021 coin resolves to 0.999 purity with exact fine troy-ounce calculation

#### Scenario: Resolving World LMU or Sovereign Gold offline
- **WHEN** `match_static_reference` is queried for a British Gold Sovereign, Swiss 20 Francs Vreneli, or Mexican 50 Pesos
- **THEN** the catalog resolves exact gross weight, purity, and AGW (`0.2354`, `0.1867`, `1.2057` ozt) locally
