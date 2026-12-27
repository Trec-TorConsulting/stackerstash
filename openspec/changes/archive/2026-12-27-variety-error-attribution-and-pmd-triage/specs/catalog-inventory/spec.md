# Spec Delta

## ADDED Requirements

### Requirement: Indexed per-item attribution and PMD triage columns
`CollectionItem` SHALL store dedicated columns for `sheldon_number`, `coneca_number`, `attribution_status`, `error_classification`, and `pmd_type`, plus composite `(workspace, <field>)` B-tree indexes across all attribution columns (`fs_number`, `vam_number`, `overton_number`, `sheldon_number`, `coneca_number`, `breen_number`, `snow_number`, `error_classification`, `attribution_status`).

#### Scenario: Migration adds columns and indexes safely
- **WHEN** the schema migration runs against an existing database containing items
- **THEN** all existing rows receive safe defaults (`""`, `UNCHECKED`, `NONE`, `NONE`) and all composite attribution indexes exist on `CollectionItem`

### Requirement: Canonical normalization and SQL filtering/sorting of attribution codes
The catalog API SHALL normalize attribution codes on write (`ItemIn`, `ItemPatch`, variety patch endpoint) to canonical uppercase hyphenated formats (e.g., `FS-101`, `VAM-14`, `O-101`, `S-1`, `DDO-001`) and SHALL support exact/prefix SQL filtering, sorting, and free-text `q` search across all attribution columns in `list_items`.

#### Scenario: Filter and sort vault by FS and VAM numbers
- **WHEN** a user queries `GET /api/v1/catalog/items` with `fs_number=fs 101` or `has_attribution=true` or `error_classification=DIE_VARIETY` or `sort=fs_number`
- **THEN** the API normalizes the filter value, executes an indexed SQL query scoped to the workspace, and returns matching sorted items without scanning `attributes` JSON

#### Scenario: Attribution fields are editable via allowlist with provenance protection
- **WHEN** a user submits `sheldon_number`, `coneca_number`, `attribution_status`, `error_classification`, or `pmd_type` via `ItemIn` or `ItemPatch`
- **THEN** the API validates enum bounds, normalizes catalog codes, persists the fields, and marks their `specs_provenance` as `USER`
