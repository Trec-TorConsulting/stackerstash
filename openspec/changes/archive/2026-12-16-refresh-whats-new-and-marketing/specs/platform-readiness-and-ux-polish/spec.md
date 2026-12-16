# Spec Delta

## MODIFIED Requirements

### Requirement: What's new
The web app SHALL show a What's New dialog the first time a signed-in user loads a given product version, listing the user-visible changes for that version. Dismiss SHALL persist in the browser for that version. Later versions SHALL show again. The dialog SHALL NOT block the dashboard after dismiss. When a release ships user-visible product changes, the version key SHALL be bumped and the dialog entries SHALL describe those changes.

#### Scenario: First visit of a version shows the dialog
- **WHEN** a signed-in user loads a version they have not dismissed
- **THEN** the dialog lists that version's notes

#### Scenario: Dismissed version stays dismissed
- **WHEN** the user dismisses the dialog and reloads the same version
- **THEN** the dialog does not open again

#### Scenario: New release bumps version and surfaces current notes
- **WHEN** a signed-in user who dismissed an older What's New version loads a newer version key after user-visible changes shipped
- **THEN** the dialog opens again and lists notes for the newer version, including platform scans, 2×2 flip coin capture, and graded-slab photo improvements when those are in that release

## ADDED Requirements

### Requirement: What's New stays current with shipped UX
Product releases that change user-visible web app behavior SHALL update the What's New version key and entry list in the same change that ships those behaviors, so collectors see an accurate once-per-version popup rather than stale notes from a prior release.

#### Scenario: Feature change includes What's New update
- **WHEN** a change ships a user-visible web capability that collectors should notice on next load
- **THEN** that change also bumps the What's New version key and adds or revises entries that describe the capability
