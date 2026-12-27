# Spec Delta

## ADDED Requirements

### Requirement: Denormalized indexed physical-authentication summary on CollectionItem
`CollectionItem` SHALL persist `physical_auth_status`, `last_verified_at`, `measured_weight_g`, `measured_diameter_mm`, `measured_thickness_mm`, `measured_sg`, `measured_ping_hz`, `magnetic_response`, `weight_tolerance_g`, `specific_gravity_target`, and `ping_frequency_hz_target` with composite indexes on `(workspace, physical_auth_status)`, `(workspace, last_verified_at)`, and `(workspace, magnetic_response)`. `list_items` SHALL read these columns directly without per-item `.exists()` queries.

#### Scenario: Vault list filters by verification status without N+1 queries
- **WHEN** a user requests `GET /api/v1/catalog/items?physical_auth_status=FAILED` or `sort=last_verified_at`
- **THEN** `list_items` uses the indexed column directly in SQL and executes zero per-item `PhysicalVerificationLog.exists()` queries
