# paper-money-expansion Specification

## Purpose

Extends paper money knowledge to security features, grading, historical US types, world notes and other paper.

## Requirements

### Requirement: Security features by design
For each US denomination and design in circulation, the corpus SHALL list security features with location and how to check them.

#### Scenario: 100 dollar note
- **WHEN** a Series 2009A 100 dollar note is queried
- **THEN** the security ribbon and color-shifting features are listed

#### Scenario: Older design
- **WHEN** a 1928 gold certificate is queried
- **THEN** no modern watermark is listed

### Requirement: Banknote grading scale
Banknotes SHALL use their own grading scale per service, including numeric grades, paper quality designations, net grades and comments.

#### Scenario: Numeric wins
- **WHEN** "Gem Uncirculated 66" is parsed
- **THEN** the grade is 66

#### Scenario: Net
- **WHEN** a net grade is parsed
- **THEN** it is stored as a net grade

### Requirement: US type coverage
The corpus SHALL cover each federal note type and denomination issued since 1861, including Demand, Legal Tender, Compound Interest, Interest Bearing, Silver, Gold, Treasury, National Bank, National Gold Bank, Federal Reserve Bank and Federal Reserve notes, and web-press notes.

#### Scenario: Treasury note
- **WHEN** an 1891 Treasury note is queried
- **THEN** the type is returned

#### Scenario: Number correction
- **WHEN** the 1899 one dollar Lyons and Roberts silver certificate is queried
- **THEN** its catalog number is 226

### Requirement: National bank charters
The corpus SHALL map national bank charter numbers to bank name, city, state and charter period from public records.

#### Scenario: Charter
- **WHEN** a charter number is entered
- **THEN** the bank and location are returned

### Requirement: Known duplicate serials
Publicly documented duplicate serial ranges SHALL be recorded and flagged on matching notes.

#### Scenario: Duplicate range
- **WHEN** a 2013 one dollar star note in a documented duplicate range is saved
- **THEN** a possible duplicate notice is shown

### Requirement: World notes per issue
For the countries on the world banknote checklist, each denomination of each covered series SHALL be a record with issuer, dates, dimensions, substrate and security features.

#### Scenario: Single note
- **WHEN** a specific Canadian polymer denomination is queried
- **THEN** one record for that note is returned

### Requirement: World serial rules
Where published, a world series SHALL define its serial format, replacement note markers and check digit algorithm, and analysis SHALL apply them.

#### Scenario: Euro checksum
- **WHEN** a euro serial with a wrong check digit is analyzed
- **THEN** the checksum failure is reported

#### Scenario: Replacement
- **WHEN** a serial carries the series' replacement prefix
- **THEN** it is marked as a replacement note

### Requirement: Legal tender status
Legal tender status SHALL be stored with withdrawal date and exchange terms.

#### Scenario: Withdrawn
- **WHEN** a Canadian 1000 dollar note is queried
- **THEN** it is shown as no longer legal tender since 2021

### Requirement: Other historical paper
The corpus SHALL cover the checklist for Confederate, colonial and continental, obsolete bank, military payment certificate and fractional currency issues, and US savings bond series with issue periods and terms.

#### Scenario: Bond
- **WHEN** a Series E savings bond is queried
- **THEN** its issue period and terms are returned

#### Scenario: Confederate
- **WHEN** a Confederate type on the checklist is queried
- **THEN** denomination and year are returned
