# coin-variety-and-condition-reference Specification

## Purpose

Describes how to recognize mint errors, die varieties, damage and grading designations on coins.

## Requirements

### Requirement: Mint error taxonomy
The corpus SHALL define a hierarchy of planchet, die and striking errors. Each class SHALL have a definition, observable diagnostics, applicable severity measures and common lookalikes.

#### Scenario: Previously missing classes
- **WHEN** the taxonomy is queried
- **THEN** blank planchet, partial collar, uniface strike, missing clad layer, transitional error, die crack, retained cud and mule are present

#### Scenario: Severity
- **WHEN** an off-center strike is recorded
- **THEN** the percentage off center can be stored with it

### Requirement: Doubled die classes
Doubled dies SHALL be classifiable by hub doubling class, each with a description of its appearance.

#### Scenario: Class lookup
- **WHEN** a doubled die class is queried
- **THEN** its characteristic appearance is returned

### Requirement: Controlled vocabularies
Error classification and rarity SHALL use single controlled vocabularies shared by corpus, API and clients.

#### Scenario: Synonym
- **WHEN** input uses a known synonym
- **THEN** it is normalized to the canonical term

### Requirement: Verified major varieties
The corpus SHALL contain one record per variety on the major variety checklist. Each SHALL link to its parent issue and give catalog identifiers by system, affected side and specific diagnostics.

#### Scenario: Linked variety
- **WHEN** the 1887 Morgan dollar is queried
- **THEN** the Donkey Tail variety is returned as VAM-25A

#### Scenario: Duplicate
- **WHEN** the same variety is entered twice for one issue
- **THEN** the build fails

#### Scenario: Multiple systems
- **WHEN** a variety has identifiers in two systems
- **THEN** both are stored on one record

### Requirement: Permitted variety content
Variety descriptions SHALL be original or licensed. Bulk import of a numbering compilation SHALL require a recorded license.

#### Scenario: Unlicensed import
- **WHEN** an import names a compilation without a license
- **THEN** the import is refused

### Requirement: Damage and details diagnostics
The corpus SHALL define diagnostics for cleaning, whizzing, tooling, artificial toning, environmental damage, PVC residue, scratches, holes, plugging, repairs, filing, bending, solder and mount removal, mapped to each service's details terms.

#### Scenario: Details term
- **WHEN** a label reads "AU Details Repaired"
- **THEN** the repaired reason is recognized

#### Scenario: PVC
- **WHEN** a user looks up green residue
- **THEN** PVC damage is among the results with guidance

### Requirement: Mint-made oddities are distinct from damage
Conditions produced at the mint that carry no premium, such as machine doubling, die deterioration and plating blisters, SHALL be classified separately from post-mint damage.

#### Scenario: Machine doubling
- **WHEN** a user identifies flat shelf-like doubling in triage
- **THEN** it is classified as a mint-made oddity and not as post-mint damage

### Requirement: Triage covers major classes
Triage SHALL lead to outcomes for the major error and damage classes, SHALL suggest rather than confirm a specific variety until the user confirms it, and SHALL NOT advise actions that can harm a coin.

#### Scenario: Clip
- **WHEN** a user follows the path for a curved missing section
- **THEN** clipped planchet is an outcome with its diagnostics

#### Scenario: Suggestion
- **WHEN** triage indicates a doubled die
- **THEN** matching varieties are suggested for confirmation

### Requirement: Designation eligibility per service
Eligibility rules SHALL be defined per grading service by designation, eligible types, year range, minimum grade, composition and strike type, using each service's own code.

#### Scenario: Service code
- **WHEN** Full Steps on a Jefferson nickel is queried
- **THEN** each service returns its own code, including 5FS and 6FS where used

#### Scenario: Composition
- **WHEN** red designation is queried for a 1943 steel cent
- **THEN** it is not eligible

#### Scenario: Grade floor
- **WHEN** a strike designation is queried below its minimum grade
- **THEN** it is not eligible

### Requirement: Designation coverage
Rules SHALL include strike, color, cameo and prooflike designations, Full Torch, specimen and Special Mint Set grades, plus and star modifiers, and release designations.

#### Scenario: Full Torch
- **WHEN** "MS65FT" on a Roosevelt dime is parsed
- **THEN** the Full Torch designation is recognized for services that use it
