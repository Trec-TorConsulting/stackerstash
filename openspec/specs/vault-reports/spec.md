# vault-reports Specification

## Purpose

Give every signed-in collector reports that compare their vault with cost, metal weight, melt, and the live market, without replacing tax or insurance exports.

## Requirements

### Requirement: Reports for every vault viewer
The system SHALL offer a Reports page to every signed-in user who can view the vault, on every plan. A read-only member can open the reports and cannot change items from them.

#### Scenario: Viewer opens reports
- **WHEN** a read-only member opens Reports
- **THEN** the reports for that vault load and no edit control is offered

### Requirement: Good time to sell comparison
The system SHALL rank owned items that have a positive fine metal weight and a purchase price by how far the current liquidation bid and retail market sit above that purchase price and above the user's average cost per troy ounce for the same metal. The page SHALL say this is a comparison of the vault to the live market, not a recommendation to sell. Items missing a weight or a purchase price SHALL be listed apart as incomplete and SHALL NOT be ranked as ready to sell.

#### Scenario: Item is above the user's cost
- **WHEN** an owned silver round has a fine weight, a purchase price, and a liquidation bid above that price and above the user's average silver cost per ounce
- **THEN** the good-time-to-sell report includes that item in the ranked comparison and states that the ranking is not a sell instruction

#### Scenario: Item cannot be compared
- **WHEN** an owned gold coin has no purchase price
- **THEN** the report lists it under incomplete and does not rank it as ready to sell

### Requirement: Metal allocation report
The system SHALL show fine troy ounces and current melt value grouped by gold, silver, platinum, palladium, and copper, plus the share of vault melt each metal represents. Items with no positive fine weight SHALL be counted as missing, not as zero ounces of metal.

#### Scenario: Vault holds silver and gold
- **WHEN** a user opens the allocation report and the vault has fine silver ounces and fine gold ounces
- **THEN** each metal shows its fine ounces, melt value, and share of vault melt

### Requirement: Missing weight report
The system SHALL list every gold, silver, platinum, palladium, and copper item, and every Goldback and Silverback, whose fine weight is missing or zero.

#### Scenario: Round saved without a weight
- **WHEN** a silver round has a fine weight of zero
- **THEN** the missing-weight report includes that round

### Requirement: Premium and under-melt report
The system SHALL list owned items whose retail market is above melt and whose retail market is below melt, showing the dollar gap. Items with no positive fine weight SHALL be omitted from both lists.

#### Scenario: Market is under melt
- **WHEN** an item has a positive fine weight and a retail market below its melt
- **THEN** the report shows that item on the under-melt list with the dollar gap

### Requirement: Cost basis gap report
The system SHALL list owned items that have no purchase price, because gain and the sell comparison cannot be computed for them.

#### Scenario: Purchase price is blank
- **WHEN** an owned item has no purchase price
- **THEN** the cost basis gap report includes that item

### Requirement: Container count report
The system SHALL list items grouped by storage container, including items with no container, so the user can check the physical vault against the catalog.

#### Scenario: Item has no container
- **WHEN** an owned item is not assigned to a container
- **THEN** the container count report lists it in the unassigned group

### Requirement: Existing exports stay linked
The system SHALL link from Reports to the existing Form 8949 export and the insurance packet. This change SHALL NOT change who can run those exports or what they contain.

#### Scenario: User follows the tax link
- **WHEN** a user opens the tax link from Reports
- **THEN** they reach the existing tax export, with the same plan rules as before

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

### Requirement: Vault review health summary and actionable flags
The system SHALL persist per-workspace vault review run results (`last_reviewed_at`, `last_kb_synced_at`, auto-updated item/photo counts, skipped locked counts, and actionable gap flags) and surface a read-only **Vault Review & Health** section in `GET /api/v1/valuation/reports` and Web and Mobile Reports views.

#### Scenario: Reports page displays latest vault review summary and gaps
- **WHEN** a vault member opens Reports after a scheduled or manual vault review run completes
- **THEN** the Vault Review & Health section shows `last_reviewed_at`, `last_kb_synced_at`, counts of updated items and cleaned photos, and flagged items for missing obverse/reverse photos, glare/blur warnings, or missing cost basis

#### Scenario: Read-only viewer sees review summary without edit controls
- **WHEN** a `VIEWER` role member opens Reports
- **THEN** the Vault Review & Health summary and flagged item list render without item or photo mutation controls
