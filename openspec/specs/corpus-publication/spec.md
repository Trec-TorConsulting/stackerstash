# corpus-publication Specification

## Purpose

Ensures each static fact is authored once and reaches the server, clients and prompts unchanged.

## Requirements

### Requirement: Single authored source
Each static fact SHALL be authored in exactly one corpus location. Packs, client data files and other copies SHALL be generated from it.

#### Scenario: Hand edit of a copy
- **WHEN** a generated client data file is edited by hand
- **THEN** CI fails and reports the drift

#### Scenario: Conflicting facts
- **WHEN** two authored records give different values for the same fact
- **THEN** the build fails

### Requirement: Runtime rules read corpus data
Server rules for composition, series years, storage fit, grading designations, certification patterns and Goldback denominations SHALL read their facts from published corpus data.

#### Scenario: Fact changes
- **WHEN** a storage fit value changes in the corpus and is published
- **THEN** the server recommendation reflects it without a code change

### Requirement: Every published table has a consumer
Each published table SHALL declare at least one runtime consumer. CI SHALL fail when a table has none.

#### Scenario: Orphan table
- **WHEN** a table is added without a consumer
- **THEN** CI fails and names the table

### Requirement: Lossless sync
Syncing the corpus into serving stores SHALL preserve every published field, SHALL update existing records, and SHALL map each field to a destination with the same meaning.

#### Scenario: World coin
- **WHEN** a world issue with issuer, metal, diameter and dates is synced
- **THEN** all four are present in the serving store

#### Scenario: Update
- **WHEN** a published value changes
- **THEN** the next sync overwrites the served value

#### Scenario: Survival meaning
- **WHEN** an estimate covers all mint state grades
- **THEN** it is not stored as MS65 survival

#### Scenario: Atomic publish
- **WHEN** a sync fails midway
- **THEN** the previous version remains fully in service

### Requirement: Accurate manifest
Manifest table lists, counts and versions SHALL be derived by the build.

#### Scenario: Count changes
- **WHEN** records are added
- **THEN** the built manifest shows the new count

### Requirement: Set templates come from the corpus
Collection set templates SHALL be loaded from the corpus set definitions.

#### Scenario: New set
- **WHEN** a set definition is published
- **THEN** it becomes available to collection completeness after sync
