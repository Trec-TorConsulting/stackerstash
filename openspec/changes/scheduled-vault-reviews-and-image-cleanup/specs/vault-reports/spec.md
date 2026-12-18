# Spec Delta

## ADDED Requirements

### Requirement: Vault review health summary and actionable flags
The system SHALL persist per-workspace vault review run results (`last_reviewed_at`, `last_kb_synced_at`, auto-updated item/photo counts, skipped locked counts, and actionable gap flags) and surface a read-only **Vault Review & Health** section in `GET /api/v1/valuation/reports` and Web and Mobile Reports views.

#### Scenario: Reports page displays latest vault review summary and gaps
- **WHEN** a vault member opens Reports after a scheduled or manual vault review run completes
- **THEN** the Vault Review & Health section shows `last_reviewed_at`, `last_kb_synced_at`, counts of updated items and cleaned photos, and flagged items for missing obverse/reverse photos, glare/blur warnings, or missing cost basis

#### Scenario: Read-only viewer sees review summary without edit controls
- **WHEN** a `VIEWER` role member opens Reports
- **THEN** the Vault Review & Health summary and flagged item list render without item or photo mutation controls
