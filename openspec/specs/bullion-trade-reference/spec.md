# bullion-trade-reference Specification

## Purpose

Supports trading and identifying bullion through refiner status, bar specifications, eligibility rules, marks and measures.

## Requirements

### Requirement: Accreditation history
Accreditation SHALL be recorded per refinery, metal and accrediting body with status and effective dates.

#### Scenario: Metal specific
- **WHEN** a refinery accredited only for silver is queried for gold
- **THEN** it is not shown as accredited for gold

#### Scenario: Historical
- **WHEN** a refinery later removed is queried for a year when it was listed
- **THEN** the status for that year is returned

#### Scenario: Unknown
- **WHEN** a refiner has no accreditation record
- **THEN** status is unknown

### Requirement: Accreditation coverage and rights
Coverage SHALL include the refiners on the checklist. Lists that require a license SHALL be imported only under that license.

#### Scenario: Licensed list
- **WHEN** the license for an accreditation list is recorded
- **THEN** its current and former entries for covered metals are available

### Requirement: Published bar dimensions
Bar dimensions SHALL be stored only from manufacturer publications or recorded measurements, per product and size.

#### Scenario: Measured product
- **WHEN** a 1 oz Geiger square silver bar is queried
- **THEN** the manufacturer's dimensions are returned

#### Scenario: No data
- **WHEN** a bar has no published dimensions
- **THEN** dimensions are empty

### Requirement: Dated eligibility and tax rules
Rules for US IRA eligibility, US broker reporting of precious metal sales, and UK capital gains and VAT treatment of bullion SHALL be stored with jurisdiction, effective dates, conditions and source.

#### Scenario: IRA
- **WHEN** a 22 karat Krugerrand and an American Gold Eagle are checked
- **THEN** only the Eagle is shown as eligible

#### Scenario: Effective date
- **WHEN** a rule changed on a known date
- **THEN** a query uses the rule in force on the given date

#### Scenario: UK
- **WHEN** a post-1837 gold sovereign is checked for UK capital gains
- **THEN** the exemption rule is returned with its source

### Requirement: Rules are informational
Rule results SHALL be presented as general information with source and date and SHALL NOT be presented as tax advice.

#### Scenario: Display
- **WHEN** a user views a rule result
- **THEN** the source, effective date and informational notice are visible

### Requirement: Scrap grades
Scrap valuation SHALL accept common gold karats from 8 to 24 and silver grades including 0.800, 0.835, 0.900, 0.925 and 0.958, plus a custom fineness.

#### Scenario: 0.800 silver
- **WHEN** 100 g of 0.800 silver scrap is entered
- **THEN** fine silver is 80 g

### Requirement: Trade units
Weight conversion SHALL support pennyweight, tola and tael, with the tael standard stated explicitly.

#### Scenario: Pennyweight
- **WHEN** 20 dwt is converted
- **THEN** the result is one troy ounce

#### Scenario: Tael
- **WHEN** a tael value is entered
- **THEN** the chosen tael standard determines the grams

### Requirement: Vintage bars and serial rules
The corpus SHALL describe checklist vintage poured and minted bars by maker, design, size and period, and SHALL hold serial number formats and requirements for makers that publish or consistently use them.

#### Scenario: Serial rule
- **WHEN** a bar from a maker with a serial rule lacks a serial
- **THEN** the rule's guidance is applied

### Requirement: Hallmarks
The corpus SHALL record major assay office, fineness and standard marks with their meaning, country and period.

#### Scenario: Fineness mark
- **WHEN** the mark 925 is queried
- **THEN** sterling silver is returned

### Requirement: Additional metals
Rhodium SHALL be supported as a metal for identification and inventory.

#### Scenario: Rhodium bar
- **WHEN** a rhodium bar is saved
- **THEN** it is stored as rhodium
