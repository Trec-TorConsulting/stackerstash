# corpus-coverage-assurance Specification

## Purpose

Measures corpus coverage against named checklists of cited facts and keeps unreviewed high-risk records out of service.

## Requirements

### Requirement: Coverage is defined by named checklists
Each corpus domain SHALL have one or more named checklists that list the specific records expected and, where known, expected field values. Coverage SHALL NOT be judged by a minimum record count.

#### Scenario: Missing entry
- **WHEN** a checklist entry for the 1893-S Morgan dollar has no matching record
- **THEN** the checklist reports that entry as missing regardless of how many other records exist

#### Scenario: Wrong value
- **WHEN** a record exists but its mintage differs from the checklist's expected value
- **THEN** the entry is reported as failing with both values

### Requirement: Required and target checklists
Each checklist SHALL be marked required or target. A failing required checklist SHALL fail the build. A failing target checklist SHALL be reported without failing the build.

#### Scenario: Required regression
- **WHEN** a change removes a record on a required checklist
- **THEN** the build fails and names the entry

#### Scenario: Target progress
- **WHEN** a target checklist is partly covered
- **THEN** the build passes and reports the covered and missing entries

### Requirement: Every published record has a citation
Every published corpus record SHALL carry a citation naming the publisher and a locator such as a URL or bibliographic reference. The build SHALL reject a record without one, and SHALL reject a citation whose publisher cannot be the origin of that record.

#### Scenario: No citation
- **WHEN** a new record has an empty citation
- **THEN** the build fails and names the record

#### Scenario: Misattributed source
- **WHEN** a Goldback or foreign banknote record cites the Bureau of Engraving and Printing
- **THEN** the build fails

#### Scenario: Dataset citation
- **WHEN** a reviewed dataset imported from one publication assigns that publication's citation to its records
- **THEN** each record carries the citation

### Requirement: High-risk retained records are reviewed individually
Retained hand-entered variety attributions, trading card identities, star note runs and mintages from 2021 onward SHALL be withheld from the published corpus until each has been checked against a cited source.

#### Scenario: Unreviewed variety
- **WHEN** a retained variety attribution has not been checked
- **THEN** it is absent from the published corpus and from spot checks

#### Scenario: Reviewed variety
- **WHEN** a reviewer confirms the attribution and records a citation
- **THEN** the next build publishes it

### Requirement: Other retained datasets pass a sample review
Each other retained dataset SHALL be published only after a documented sample of its records has been checked. If the sample error rate exceeds the configured limit, the whole dataset SHALL be withheld for individual review.

#### Scenario: Sample passes
- **WHEN** the sampled records for a dataset are within the error limit
- **THEN** the dataset is published with its citation and the review result is stored

#### Scenario: Sample fails
- **WHEN** the error rate exceeds the limit
- **THEN** the dataset is withheld and its records need individual review

### Requirement: Coverage status lists checklist results
The operator coverage status SHALL report, per domain and checklist, the number of expected, covered, missing and failing entries and the identifiers of missing and failing entries.

#### Scenario: Operator inspects coverage
- **WHEN** an operator requests coverage status
- **THEN** the response lists each checklist with its results and no minimum-row gate
