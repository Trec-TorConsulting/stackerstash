# us-coinage-programs Specification

## Purpose

Covers United States commemorative and multi-design coin programs, official sets, privy marks and related specialist coinage.

## Requirements

### Requirement: Per-design modern programs
Every design of the State, District of Columbia and territories, America the Beautiful, American Women, Presidential, First Spouse, Native American and American Innovation programs, and the 2021 Crossing the Delaware quarter, SHALL be a distinct issue per mint and finish.

#### Scenario: Innovation dollar
- **WHEN** 2019 American Innovation dollars are listed
- **THEN** each of that year's designs appears separately

#### Scenario: Single 2021 design
- **WHEN** 2021 America the Beautiful quarters are listed
- **THEN** only Tuskegee Airmen appears

#### Scenario: Crossing the Delaware
- **WHEN** 2021 quarters are listed
- **THEN** the Crossing the Delaware design appears

### Requirement: Classic commemoratives
Every classic commemorative half dollar and gold issue from 1892 to 1954 SHALL be present with its actual mint and mintage.

#### Scenario: San Francisco issue
- **WHEN** the 1915-S Panama-Pacific half dollar is queried
- **THEN** its mint is San Francisco

#### Scenario: Full run
- **WHEN** classic commemorative half dollars are listed
- **THEN** all 144 date and mint issues are present

### Requirement: Modern commemoratives
Every modern commemorative program since 1982 SHALL list each coin by denomination, metal, mint and finish with composition and mintage.

#### Scenario: Gold commemorative
- **WHEN** a modern five dollar gold commemorative is queried
- **THEN** its composition is that issue's actual alloy

### Requirement: Annual sets
Each official annual mint set, proof set and silver proof set SHALL be recorded with its year, packaging type and the issues it contains, and its total precious metal content SHALL be computed from those issues.

#### Scenario: Set contents
- **WHEN** a 2005 silver proof set is queried
- **THEN** its constituent issues and computed silver content are returned

### Requirement: Issue-linked privy marks
Each privy mark SHALL be linked to the specific issues that bear it, with location and mintage or limit where published.

#### Scenario: Privy lookup
- **WHEN** a 2021 Morgan dollar with the CC privy is queried
- **THEN** it resolves to that privy issue

### Requirement: Program checklists
Each program in this capability SHALL have a set definition generated from its issues for collection completeness.

#### Scenario: Completeness
- **WHEN** a user tracks Native American dollars
- **THEN** the slots correspond to the published designs

### Requirement: Specialist American coinage
The corpus SHALL cover, at type level, the entries on a published scope checklist for colonial and pre-federal coins, territorial gold, federal patterns, Hawaiian coinage, US-Philippine coinage, Hard Times and Civil War tokens, so-called dollars and US Mint medals.

#### Scenario: Philippines
- **WHEN** a 1907 US-Philippine peso is queried
- **THEN** it is not attributed to a Manila mint mark

#### Scenario: Scope
- **WHEN** an operator views specialist coverage
- **THEN** each area shows its checklist and progress

### Requirement: Licensed specialist data
Specialist records SHALL come from public-domain sources, original research or a license that permits this use. Catalog numbers from proprietary compilations SHALL be included only within that permission.

#### Scenario: No permission
- **WHEN** a pattern number compilation has no permission
- **THEN** its numbers are not imported
