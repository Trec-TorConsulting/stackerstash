# Spec Delta

## ADDED Requirements

### Requirement: Collection completeness report on Reports
When the active workspace has the collection completeness report enabled, the system SHALL include a collection completeness section on the Reports page that lists each started collection with completion progress and missing members from the completeness engine. The section SHALL be available to every signed-in vault viewer and SHALL NOT offer edit controls that change items.

#### Scenario: Viewer sees incomplete sets
- **WHEN** a read-only member opens Reports on a vault that owns a partial series and the completeness report is enabled
- **THEN** the collection completeness section lists that series with missing slots and no item-edit controls

#### Scenario: Empty vault yields empty completeness section
- **WHEN** a user opens Reports on a vault with no items that match a known set definition and the completeness report is enabled
- **THEN** the completeness section loads with no started collections (or an explicit empty state) and other report sections continue to work

### Requirement: Completeness report respects workspace toggle
When the active workspace has the collection completeness report disabled, the Reports page and reports API payload SHALL omit the collection completeness section and SHALL NOT compute or return completeness collections for that request.

#### Scenario: Toggle off hides the section
- **WHEN** a user opens Reports after the workspace owner disables the collection completeness report
- **THEN** the Reports page does not show the collection completeness section and the reports response does not include completeness collections
