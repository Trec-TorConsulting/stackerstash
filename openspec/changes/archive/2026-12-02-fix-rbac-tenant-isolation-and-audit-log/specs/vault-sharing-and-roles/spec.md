# Spec Delta

## Purpose
Fixes the `VIEWER` authorization gap on `POST /api/v1/valuation/spots/refresh` so read-only collaborators cannot trigger external spot fetches or database mutations.

## MODIFIED Requirements

### Requirement: Role-based API permission enforcement
The system SHALL enforce `OWNER`, `EDITOR`, and `VIEWER` access controls on the active vault across all catalog, container, photo, import/export, vision, appraisal, analytics, settings, workspace management, and `POST /api/v1/valuation/spots/refresh` endpoints.

#### Scenario: Viewer can read collection, analytics, and exports
- **WHEN** an authenticated `VIEWER` accesses Dashboard summary, collection items, containers, valuation history, cert verification URLs, or CSV/JSON/insurance exports
- **THEN** the system returns HTTP 200 with the active shared vault's read-only data

#### Scenario: Viewer blocked from mutating items, containers, photos, vision, or appraisals
- **WHEN** an authenticated `VIEWER` sends any create, update, delete, bulk mutation, photo upload/rotate/primary/delete, CSV import, Vision AI identify, or item appraisal request
- **THEN** the system denies the action with HTTP 403 and makes no vault modifications

#### Scenario: Editor can catalog, import, run vision identification, and trigger appraisals
- **WHEN** an authenticated `EDITOR` creates or edits items, manages containers and photos, imports CSVs, runs Vision AI identification, or triggers item appraisals in the shared vault
- **THEN** the system executes those operations against the shared vault and persists the changes

#### Scenario: Editor and Viewer blocked from vault settings, deletion, and BYOK management
- **WHEN** an `EDITOR` or `VIEWER` attempts to update vault settings (`PATCH /settings/workspace` or `PATCH /auth/workspaces/{id}`), set default, delete the vault, or read/write/delete BYOK credentials
- **THEN** the system rejects the request with HTTP 403

#### Scenario: Viewer blocked from triggering spot price refresh
- **WHEN** an authenticated `VIEWER` invokes `POST /api/v1/valuation/spots/refresh`
- **THEN** the system rejects the request with HTTP 403 via `require_editor(request)` without calling external spot APIs or mutating `SpotPriceSnapshot` or `CollectionItem` records
