# corpus-stewardship Specification

## Purpose

Keeps the knowledge base accurate and current through reviewed corrections and scheduled intake.

## Requirements

### Requirement: Report an error
Users SHALL be able to report an error on a record or field with a description and optional source. Reports SHALL be rate limited and visible only to the reporter and operators.

#### Scenario: Submit
- **WHEN** a user reports a wrong mintage
- **THEN** the report is stored as open and the published value is unchanged

#### Scenario: Limit
- **WHEN** a user exceeds the report limit
- **THEN** further reports are refused for the period

### Requirement: Review queue
Operators SHALL review reports and proposed changes in one queue and accept, reject or merge them with a note. Reporters SHALL see the outcome of their reports.

#### Scenario: Accept
- **WHEN** an operator accepts a correction
- **THEN** an approved change with source and reviewer is prepared for the next corpus release

#### Scenario: Reject
- **WHEN** an operator rejects a report
- **THEN** the reporter sees the outcome and note

### Requirement: Approved changes reach the source
Accepted changes SHALL be exported as edits to the authored corpus and take effect only through a normal release.

#### Scenario: Export
- **WHEN** an operator exports accepted changes
- **THEN** the output applies cleanly to the corpus sources and passes the build

### Requirement: Urgent suppression
Operators SHALL be able to suppress a published record or field immediately, ahead of the next release, with an audit entry.

#### Scenario: Suppress
- **WHEN** an operator suppresses a field
- **THEN** server responses omit it at once

### Requirement: Scheduled intake
Registered feeds for mintages, star note runs, new issues and card sets SHALL be polled on their configured schedule. New or changed records SHALL enter the review queue, except feeds registered for automatic acceptance.

#### Scenario: New mintage
- **WHEN** a monthly feed reports a new figure
- **THEN** a proposed change appears in the queue

#### Scenario: Feed failure
- **WHEN** a feed fails or changes format
- **THEN** the failure is logged, operators are alerted, and published data is untouched

### Requirement: Freshness tracking
Each source SHALL have a review interval, and operators SHALL see sources and datasets that are overdue.

#### Scenario: Overdue
- **WHEN** a dataset passes its review date
- **THEN** it appears in the overdue list
