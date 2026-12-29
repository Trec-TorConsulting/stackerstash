# bullion-reference Specification

## Purpose

Provides specifications for bullion products and the physical data used to check authenticity.

## Requirements

### Requirement: Bullion by program, size and era
For each covered sovereign program the corpus SHALL record every size and metal by era, with gross weight, fineness, fine weight, diameter, thickness, edge and face value.

#### Scenario: Britannia eras
- **WHEN** 1 oz silver Britannias of 2012 and 2013 are queried
- **THEN** fineness is 0.958 and 0.999 respectively

#### Scenario: Philharmonic
- **WHEN** a silver Philharmonic is queried
- **THEN** it is 1 oz with a 1.50 euro face value, issued from 2008

#### Scenario: Size start
- **WHEN** a 1980 quarter ounce gold Maple Leaf is queried
- **THEN** no such issue exists

### Requirement: Program coverage
Coverage SHALL include American Eagles and Buffalo, Maple Leaf, Krugerrand, Britannia, Philharmonic, Panda, Libertad, Kangaroo, Kookaburra, Koala, Lunar and Queen's Beasts programs, including sizes above one ounce that those programs issued.

#### Scenario: Kilo
- **WHEN** a one kilo Kookaburra is queried
- **THEN** its specification is returned

### Requirement: Dated security features
Security features SHALL be linked to the program, metal, sizes and years that carry them.

#### Scenario: Gold Maple
- **WHEN** gold Maple Leafs of 2013 and 2015 are queried
- **THEN** radial lines are listed only from 2015

### Requirement: Bullion mintages
Mintage or sales figures SHALL be recorded per issue where the issuing mint publishes them.

#### Scenario: 1996 Eagle
- **WHEN** the 1996 American Silver Eagle bullion coin is queried
- **THEN** mintage is 3,603,386

### Requirement: Unified physical properties
One table SHALL give density, electrical conductivity and magnetic behavior for each pure metal and alloy in use, including common counterfeit metals, each with a source. All consumers SHALL read from it.

#### Scenario: Consistency
- **WHEN** density for an alloy is requested by hydration, verification and both clients
- **THEN** the same value is returned

#### Scenario: Tungsten
- **WHEN** tungsten is queried
- **THEN** its properties are available for comparison

### Requirement: Per-issue tolerances
Verification tolerances for weight, diameter and thickness SHALL come from the issue's specification where published. Where none is published, the result SHALL say a general tolerance was used.

#### Scenario: Published tolerance
- **WHEN** an issue with a mint tolerance is verified
- **THEN** that tolerance is applied

#### Scenario: General tolerance
- **WHEN** an issue without one is verified
- **THEN** the result notes the general tolerance

### Requirement: Counterfeit diagnostics
The corpus SHALL hold diagnostics for frequently counterfeited issues, including Pandas, British sovereigns, Chinese dollars, Krugerrands, Maple Leafs and ancient coins, each with observable checks and the genuine specification.

#### Scenario: Sovereign
- **WHEN** a gold sovereign is opened
- **THEN** sovereign counterfeit diagnostics are shown

#### Scenario: Scope
- **WHEN** a diagnostic applies to certain years
- **THEN** it is not shown outside them
