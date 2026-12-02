# Spec Delta

## Purpose
Enforces `is_staff` vs `is_superuser` privilege separation, decouples `GlobalAdminAuth` from `WorkspaceAuth`, adds an immutable security `AuditLog`, and redacts internal `admin_notes` from customer responses.

## MODIFIED Requirements

### Requirement: Operator admin portal
The system SHALL authenticate Global Admins via `JWTUserAuth` without requiring a `WorkspaceMembership` or failing on `X-Workspace-Id`, restrict `is_staff` changes, superuser modifications, and `ADMIN_OVERRIDE` billing overrides to `is_superuser`, and redact `admin_notes` from customer-facing billing payloads.

#### Scenario: Non-staff user blocked from admin portal
- **WHEN** a standard collector user navigates to the admin portal
- **THEN** the system denies access and requires staff/superuser privileges

#### Scenario: User row aggregates metrics across multiple vaults
- **WHEN** an operator views the admin users list for a collector who owns 3 vaults with items in multiple vaults
- **THEN** the user summary reports `workspace_count` = 3, identifies their default `primary_workspace`, and aggregates `item_count`, `container_count`, and `total_market_value` across all vaults the user belongs to

#### Scenario: Non-superuser staff blocked from promoting admins, demoting superusers, or granting overrides
- **WHEN** an `is_staff=true, is_superuser=false` operator attempts to set `is_staff=true`, modify a superuser account, or assign an `ADMIN_OVERRIDE` tier
- **THEN** the system rejects the request with HTTP 403 and records the denied attempt

#### Scenario: Workspace-less superuser authenticates to admin API regardless of X-Workspace-Id
- **WHEN** a CLI-created `is_superuser` account with zero `WorkspaceMembership` records calls `/api/v1/admin/*` (with or without a foreign `X-Workspace-Id` header)
- **THEN** `GlobalAdminAuth` authenticates the superuser without requiring a workspace

#### Scenario: Customer billing status redacts internal admin_notes
- **WHEN** an end user requests `GET /api/v1/billing/status` for a `DedicatedServerInstance` containing internal `admin_notes`
- **THEN** the response omits `admin_notes` completely

## ADDED Requirements

### Requirement: Immutable admin and security audit log
The system SHALL record an append-only `AuditLog` database entry and structured `security.audit` log for all Global Admin mutations, RBAC/member changes, BYOK credential updates/deletions, billing overrides, and authentication/webhook security events.

#### Scenario: Admin mutation and member role change recorded in AuditLog
- **WHEN** an operator updates a user or dedicated instance, or a vault owner changes a member role or BYOK credential
- **THEN** an immutable `AuditLog` row (actor, action, target, diff, client IP, correlation ID, UTC timestamp) is persisted atomically with the mutation
