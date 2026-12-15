# Spec Delta

## ADDED Requirements

### Requirement: Workspace collection completeness report preference
The system SHALL store a per-workspace `collection_completeness_report_enabled` preference (enabled by default) and allow workspace owners to toggle it in Settings. Non-owners SHALL see the current value and SHALL NOT change it.

#### Scenario: Owner disables the completeness report
- **WHEN** a workspace owner toggles the collection completeness report off in Settings and saves
- **THEN** the system persists `collection_completeness_report_enabled = false` for the active workspace

#### Scenario: New workspaces default to enabled
- **WHEN** a user creates a new vault
- **THEN** `collection_completeness_report_enabled` is true until the owner changes it

#### Scenario: Viewer cannot change the toggle
- **WHEN** a read-only vault member attempts to change `collection_completeness_report_enabled`
- **THEN** the system rejects the change and leaves the preference unchanged

## MODIFIED Requirements

### Requirement: Multi-vault creation and listing
The system SHALL allow authenticated users to create additional isolated vaults (`Workspace` records with name, optional description, currency, auto-sort preference, and collection completeness report preference) and list all vaults they belong to, automatically marking the signup vault as default.

#### Scenario: Create a secondary vault
- **WHEN** an authenticated user submits `POST /api/v1/auth/workspaces` with a valid vault name (such as `"IRA Bullion"`) and optional description
- **THEN** the system creates a new workspace owned by that user with a unique slug, `is_default = false`, and owner membership, returning HTTP 201

#### Scenario: Empty or whitespace-only vault name rejected
- **WHEN** an authenticated user submits `POST /api/v1/auth/workspaces` or `PATCH /api/v1/auth/workspaces/{workspace_id}` with an empty or whitespace-only name
- **THEN** the system rejects the request with HTTP 400 and makes no database changes

#### Scenario: List user vaults with summary metrics
- **WHEN** an authenticated user requests `GET /api/v1/auth/workspaces`
- **THEN** the system returns all vaults where the user has membership, ordered with the default vault first, including `id`, `name`, `slug`, `description`, `default_currency`, `auto_sort_enabled`, `collection_completeness_report_enabled`, `is_default`, `item_count`, and `total_market_value`
