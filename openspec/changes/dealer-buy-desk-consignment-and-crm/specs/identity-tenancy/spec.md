# Spec Delta: identity-tenancy

## Purpose

Adds `workspace_kind` so shop inventory and personal collections stay in separate vaults. Dealer Mode commercial APIs require a `SHOP` workspace; collector flows continue on `PERSONAL`.

## ADDED Requirements

### Requirement: Personal and shop workspace kinds
The system SHALL persist `workspace_kind` on every `Workspace` as either `PERSONAL` or `SHOP`, defaulting new signup vaults to `PERSONAL`, migrating all pre-existing workspaces to `PERSONAL`, and returning `workspace_kind` on workspace list and auth/me payloads.

#### Scenario: Signup vault is personal
- **WHEN** a new user registers
- **THEN** the system creates their default workspace with `workspace_kind = PERSONAL`

#### Scenario: Existing workspaces migrate to personal
- **WHEN** the workspace_kind migration runs against workspaces that have no kind set
- **THEN** every existing workspace is set to `PERSONAL` without data loss

### Requirement: Shop workspace creation requires Dealer Pro
When tier enforcement is active, the system SHALL allow `POST /api/v1/auth/workspaces` with `workspace_kind = SHOP` only for accounts whose effective tier is `DEALER_PRO` or `DEDICATED`, returning HTTP `402` (`PLAN_LIMIT_REACHED`, `required_tier: "DEALER_PRO"`) otherwise. Creating additional `PERSONAL` vaults continues to follow owned-vault quota rules only.

#### Scenario: Dealer Pro creates a shop workspace
- **WHEN** a `DEALER_PRO` user calls `POST /api/v1/auth/workspaces` with `workspace_kind = "SHOP"` and a valid name
- **THEN** the system creates the workspace with `workspace_kind = SHOP` and returns HTTP 201

#### Scenario: Unlimited user blocked from creating a shop workspace
- **WHEN** an `UNLIMITED` user calls `POST /api/v1/auth/workspaces` with `workspace_kind = "SHOP"` while tier enforcement is active
- **THEN** the system rejects the request with HTTP 402 and `required_tier: "DEALER_PRO"`

#### Scenario: Personal secondary vault still allowed on Plus
- **WHEN** a `PLUS` user who owns fewer than 10 vaults creates a workspace with `workspace_kind = "PERSONAL"` (or omits kind)
- **THEN** the system creates a `PERSONAL` workspace with HTTP 201 subject to vault quotas

### Requirement: Dealer APIs require an active shop workspace
The system SHALL reject dealer-suite API requests (`/api/v1/dealer/*` and future `/api/v1/pos/*` commercial routes) when the active `X-Workspace-Id` workspace has `workspace_kind != SHOP`, returning HTTP `403` with code `SHOP_WORKSPACE_REQUIRED`, even if the account tier is `DEALER_PRO`.

#### Scenario: Dealer tier on personal vault cannot open Buy Desk
- **WHEN** a `DEALER_PRO` user with active workspace kind `PERSONAL` calls `POST /api/v1/dealer/buy-tickets/`
- **THEN** the system rejects the request with HTTP 403 and code `SHOP_WORKSPACE_REQUIRED`

#### Scenario: Same user succeeds after switching to shop vault
- **WHEN** that user switches `X-Workspace-Id` to a `SHOP` workspace they own or can edit and retries the Buy Desk commit
- **THEN** the system proceeds with normal dealer-tier and RBAC checks

### Requirement: Shop staff use real workspace memberships
The system SHALL manage shop employees exclusively through existing workspace invitations and `OWNER` / `EDITOR` / `VIEWER` memberships on the `SHOP` workspace. v1 SHALL NOT introduce PIN-only staff identities without a linked user account.

#### Scenario: Owner invites shop editor
- **WHEN** a shop `OWNER` invites a staff email as `EDITOR` to a `SHOP` workspace and the invitee accepts
- **THEN** the staff user can perform editor-allowed dealer actions in that shop workspace under their authenticated account
