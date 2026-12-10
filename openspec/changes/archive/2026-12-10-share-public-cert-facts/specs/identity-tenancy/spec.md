# Spec Delta

## MODIFIED Requirements

### Requirement: Workspace tenant isolation
The system SHALL isolate all collection items, containers, photos, valuations, and background identification or appraisal jobs strictly to the authenticated user's active vault (`Workspace`), while allowing BYOK provider credentials to resolve with primary-vault inheritance and per-vault overrides. Public cert identity facts keyed only by grading service and cert number MAY be read across vaults. Prices, raw provider bodies, photos, and item records SHALL NOT.

#### Scenario: Cross-tenant access blocked
- **WHEN** an authenticated user requests an item, container, or photo belonging to another user's workspace
- **THEN** the system denies access and returns HTTP 404 or 403 without exposing any record metadata

#### Scenario: Isolation across a user's own vaults
- **WHEN** a user owns Vault A and Vault B and creates items, containers, or slab certification numbers in Vault A
- **THEN** Vault B displays zero items or containers from Vault A and permits cataloging items with distinct or matching cert numbers independently within Vault B

#### Scenario: Shared cert identity hides the other vault's value
- **WHEN** Vault B resolves the same cert number that Vault A already priced
- **THEN** Vault B can receive the public grade and identity facts and cannot receive Vault A's market value, raw provider body, or item
