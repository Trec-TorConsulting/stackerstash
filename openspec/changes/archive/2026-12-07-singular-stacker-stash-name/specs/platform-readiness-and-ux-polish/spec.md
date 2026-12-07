# Spec Delta

## ADDED Requirements

### Requirement: Singular product name on user-visible documents
The PWA insurance report and generated document titles SHALL use the singular product name `Stacker Stash`.

#### Scenario: Insurance report heading
- **WHEN** a collector prints or views the vault inventory insurance report in the PWA
- **THEN** the report heading names `Stacker Stash` and does not say `Stackers Stash`

#### Scenario: Exported document metadata
- **WHEN** the system generates a tax export, thermal label PDF, dealer packet, or listing vendor field
- **THEN** the visible title, author, or vendor is `Stacker Stash`
