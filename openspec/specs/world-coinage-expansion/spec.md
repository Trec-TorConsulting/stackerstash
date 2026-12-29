# world-coinage-expansion Specification

## Purpose

Extends world coverage to mints, external references, ancient and pre-modern coinage and modern commemoratives.

## Requirements

### Requirement: World mints and privy marks
The corpus SHALL record mints and privy marks for covered issuers with mark, facility and active period, and SHALL resolve a mark only within issuer and period.

#### Scenario: Munich
- **WHEN** `D` on an 1890 German coin is resolved
- **THEN** Munich is returned

#### Scenario: Period
- **WHEN** the same mark meant different mints in different periods
- **THEN** the period decides

### Requirement: External references
Types and issues SHALL hold identifiers for external catalogs such as Nomisma, OCRE and Numista, and SHALL be findable by them.

#### Scenario: Find by reference
- **WHEN** a user searches an OCRE identifier
- **THEN** the linked type is returned

### Requirement: External cache limits
Data fetched live from an external catalog SHALL be cached no longer than that provider's terms allow.

#### Scenario: Expiry
- **WHEN** a cached response passes the provider's limit
- **THEN** it is discarded

### Requirement: Open ancient datasets
The corpus SHALL import Roman imperial, Roman Republican and Macedonian royal types from the OCRE, CRRO and PELLA datasets with ruler or issuer, denomination, mint, date range, legends and reference, preserving attribution and share-alike terms.

#### Scenario: Imported type
- **WHEN** an imported RIC reference is queried
- **THEN** ruler, mint, dates and attribution are returned

#### Scenario: Separation
- **WHEN** the dataset is exported
- **THEN** it remains a separately identified share-alike dataset

### Requirement: Ancient legend matching
Ancient ruler matching SHALL use legends attested on coins and SHALL return every plausible ruler when a legend is shared.

#### Scenario: Shared name
- **WHEN** a legend containing only ANTONINVS is read
- **THEN** several candidate rulers are returned

#### Scenario: Attested form
- **WHEN** an attested legend of Gaius known as Caligula is read
- **THEN** that ruler is matched

### Requirement: Euro commemoratives
Every 2 euro commemorative issue SHALL be recorded with country, year, subject and mintage where published.

#### Scenario: Joint issue
- **WHEN** a joint commemorative year is queried
- **THEN** one issue per participating country is listed

### Requirement: Bimetallic coins
Common circulating bimetallic coins on the checklist SHALL be recorded with ring and core metals, weight and diameter.

#### Scenario: Two pounds
- **WHEN** a bimetallic British 2 pound coin is queried
- **THEN** weight is 12 g and both metals are given

### Requirement: Other historical eras
The corpus SHALL cover the checklist of major types for Chinese cash coins, Islamic dynasties, Byzantine emperors and medieval European states, with issuer, period, denomination, metal and typical weight range.

#### Scenario: Cash coin
- **WHEN** a Qing cash coin reign title on the checklist is read
- **THEN** the reign and period are returned

#### Scenario: Typical weight
- **WHEN** an ancient or medieval type is shown
- **THEN** weight is presented as a typical range
