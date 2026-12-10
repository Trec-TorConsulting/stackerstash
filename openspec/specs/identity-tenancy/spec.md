# identity-tenancy Specification

## Purpose
Provides multi-tenant user accounts, workspace data isolation, role-based administration, and an encrypted per-user BYOK API key vault for external identification and pricing providers.

## Requirements

### Requirement: User registration and authentication
The system SHALL enforce `EmailValidator` and `AUTH_PASSWORD_VALIDATORS` on registration, require email verification before invite/billing access, issue `15`-minute access JWTs (`jti`, `iss`, `aud`, `nbf`, `token_version`) paired with rotating hashed refresh tokens, support `/auth/refresh`, `/auth/logout`, and `/auth/logout-all`, and update `last_login` on login.

#### Scenario: User signs up and logs in
- **WHEN** a new user submits valid registration credentials and logs in
- **THEN** the system creates a dedicated default workspace for that user and issues an authenticated session

#### Scenario: Invalid credentials rejected
- **WHEN** a user submits an incorrect password or unknown email
- **THEN** the system rejects the request with HTTP 401 and does not leak account existence

#### Scenario: Common or numeric-only password rejected on registration and password change
- **WHEN** a user attempts to register or change their password using a common password (such as `"password123"`) or a purely numeric password (such as `"12345678"`)
- **THEN** the system evaluates Django's configured `AUTH_PASSWORD_VALIDATORS` and rejects the request with HTTP 400 and a descriptive validation message

#### Scenario: Password change immediately revokes prior JWT access tokens
- **WHEN** an authenticated user changes their password via `POST /api/v1/auth/change-password`
- **THEN** any JWT access token issued before the password change fails authentication with HTTP 401 on subsequent API requests, and the password-change response (or re-login) provides a fresh valid token

#### Scenario: Registration requires email verification and does not enumerate accounts
- **WHEN** a user submits `POST /api/v1/auth/register` with a valid email and password
- **THEN** the system creates an unverified user (`email_verified=false`) or handles an existing email without leaking existence, sends a single-use hashed verification token, and blocks `/invites/pending` and `/invites/accept` until verified

#### Scenario: Short-lived access token refreshed and revoked on logout or password change
- **WHEN** an authenticated user refreshes via `POST /api/v1/auth/refresh`, logs out via `POST /api/v1/auth/logout` or `/auth/logout-all`, or changes their password
- **THEN** refresh tokens rotate single-use (revoking the token family on replay), logout revokes the session immediately, and rotating `token_version` invalidates prior access tokens with HTTP 401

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

### Requirement: Encrypted BYOK API key vault
The system SHALL allow each vault owner to store, update, and delete personal API credentials (Gemini, OpenAI, Anthropic Claude, Groq, OpenRouter, PCGS, Greysheet, Numista, NumisMedia, eBay, PriceCharting, PSA, Pokémon TCG, TCGplayer, Collectr, Ollama URL/Model) encrypted at rest and never returned in plaintext after save, automatically falling back to the owner's default vault credential when a secondary vault has no per-vault override.

#### Scenario: Save and mask provider key
- **WHEN** a user saves a Gemini, OpenAI, Anthropic Claude, Groq, OpenRouter, or PCGS API key in settings for the active vault
- **THEN** the system encrypts the credential at rest for that vault and returns only a masked suffix with override provenance in subsequent settings responses

#### Scenario: Secondary vault inherits default vault key
- **WHEN** a user has a Gemini, OpenAI, Anthropic Claude, or PCGS key saved on their default vault and switches to a newly created secondary vault with no local key configured
- **THEN** Vision AI, appraisals, deferred AI enrichment, and Ollama auto-sort automatically use the default vault's decrypted credential and Settings displays the key as inherited from the default vault

#### Scenario: Per-vault override and safe override removal
- **WHEN** a user saves a different API key on a secondary vault and later deletes that key on the secondary vault
- **THEN** the secondary vault uses its override key while configured, and deleting the override removes only the secondary vault's record so the secondary vault reverts to inheriting the default vault's key without deleting it

#### Scenario: Clear provider key
- **WHEN** a user removes a stored provider credential from their default vault
- **THEN** the system deletes the encrypted secret from the default vault and stops using that provider for the default vault and any secondary vaults that do not define their own override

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

### Requirement: Workspace auto-sort preference
The system SHALL store a per-workspace `auto_sort_enabled` preference (enabled by default) and allow workspace owners to toggle it in Settings.

#### Scenario: User disables auto-sort in Settings
- **WHEN** a workspace owner toggles "Auto-Sort Collection Items" off in Settings and saves
- **THEN** the system persists `auto_sort_enabled = false` for the active workspace and stops automatic background sorting for newly added items until re-enabled

### Requirement: Multi-vault creation and listing
The system SHALL allow authenticated users to create additional isolated vaults (`Workspace` records with name, optional description, currency, and auto-sort preference) and list all vaults they belong to, automatically marking the signup vault as default.

#### Scenario: Create a secondary vault
- **WHEN** an authenticated user submits `POST /api/v1/auth/workspaces` with a valid vault name (such as `"IRA Bullion"`) and optional description
- **THEN** the system creates a new workspace owned by that user with a unique slug, `is_default = false`, and owner membership, returning HTTP 201

#### Scenario: Empty or whitespace-only vault name rejected
- **WHEN** an authenticated user submits `POST /api/v1/auth/workspaces` or `PATCH /api/v1/auth/workspaces/{workspace_id}` with an empty or whitespace-only name
- **THEN** the system rejects the request with HTTP 400 and makes no database changes

#### Scenario: List user vaults with summary metrics
- **WHEN** an authenticated user requests `GET /api/v1/auth/workspaces`
- **THEN** the system returns all vaults where the user has membership, ordered with the default vault first, including `id`, `name`, `slug`, `description`, `default_currency`, `auto_sort_enabled`, `is_default`, `item_count`, and `total_market_value`

### Requirement: Vault editing, default assignment, and safe deletion
The system SHALL allow vault owners to edit vault metadata, designate any owned vault as their default vault, and delete a vault while preserving non-overridden credentials on default transfer and preventing deletion of the user's final remaining vault.

#### Scenario: Designate another vault as default
- **WHEN** an authenticated owner invokes `POST /api/v1/auth/workspaces/{workspace_id}/set-default` on a secondary vault
- **THEN** the system sets `is_default = false` on the user's prior default vault, persists `is_default = true` on the target vault, and resolves future fallback BYOK credentials from the new default vault

#### Scenario: Delete a secondary vault
- **WHEN** an authenticated owner deletes a non-default vault via `DELETE /api/v1/auth/workspaces/{workspace_id}` while owning at least one other vault
- **THEN** the system removes the vault and its scoped items, containers, photos, and overrides, and returns HTTP 204

#### Scenario: Delete the current default vault while another owned vault exists
- **WHEN** an authenticated owner deletes their default vault while another owned vault exists
- **THEN** the system promotes the earliest remaining owned vault to `is_default = true`, migrates any provider credentials from the deleted default vault that the new default vault does not already override, and then deletes the old vault

#### Scenario: Prevent deleting the last remaining vault
- **WHEN** an authenticated user attempts to delete their only remaining vault
- **THEN** the system rejects the request with HTTP 400 so every user retains at least one vault

#### Scenario: Block modifying or deleting another user's vault
- **WHEN** an authenticated user attempts to update, set default, or delete a vault they do not own
- **THEN** the system rejects the request with HTTP 403 or 404 without modifying the target vault

### Requirement: Active vault switching via request header
The system SHALL resolve the active vault from the `X-Workspace-Id` request header (falling back to the user's default vault when omitted), scope client caches per active vault, and handle invalid or unauthorized vault headers without invalidating the user's session.

#### Scenario: Switch active vault on API requests
- **WHEN** a client sends an authenticated request with `X-Workspace-Id` set to a vault the user belongs to
- **THEN** `/auth/me`, `/settings/*`, `/catalog/*`, `/valuation/*`, `/analytics/*`, and `/vision/*` execute strictly against that vault

#### Scenario: Stale or unauthorized X-Workspace-Id header handled safely
- **WHEN** a client sends a malformed UUID, deleted vault ID, or unowned vault ID in `X-Workspace-Id` alongside a valid bearer token
- **THEN** the system rejects the request with HTTP 400 (malformed ID) or HTTP 403 (unauthorized/unavailable vault) instead of HTTP 500 or HTTP 401, keeping the user's JWT session valid and allowing the client to fall back to the default vault

#### Scenario: Client cache isolation when switching vaults
- **WHEN** a user switches active vaults in the web or PWA client
- **THEN** the client persists the selected vault ID, clears/invalidates active React Query caches, and partitions offline Workbox/IndexedDB responses by active vault ID so items or metrics from the previous vault never bleed into the newly selected vault

#### Scenario: Offline IndexedDB cache never serves unauthorized or cross-vault items on 403 or 404
- **WHEN** a user switches from Vault A to Vault B (or loses access to a shared vault) and requests an item ID that existed in Vault A, causing the API to return HTTP 403 or HTTP 404
- **THEN** the client does not fall back to the IndexedDB snapshot from Vault A and surfaces the not-found/unauthorized error

#### Scenario: Logout purges all client-side vault and media caches
- **WHEN** a user logs out of the web or PWA client
- **THEN** the client clears the auth token, active workspace ID, React Query memory cache, IndexedDB offline item snapshots (`stackerstash-offline`), and Workbox runtime caches (`api-items-valuation-cache` and `item-media-cache`)

### Requirement: Navigation vault switcher and settings management UI
The system SHALL provide a persistent active-vault switcher (including quick vault creation) in both desktop and mobile navigation, and a dedicated My Vaults management section in Settings.

#### Scenario: Switch vault from desktop sidebar or mobile header
- **WHEN** a signed-in user selects a different vault from the Vault Switcher in the sidebar or mobile top bar
- **THEN** the client updates the active `X-Workspace-Id`, displays the selected vault name, and immediately refreshes Dashboard, Vault, Containers, Scan/Add, and Settings data for that vault

#### Scenario: Create and manage vaults in Settings
- **WHEN** a signed-in user opens Settings and uses the My Vaults section
- **THEN** they can create a new vault, edit any owned vault's name, description, currency, and auto-sort setting, set a default vault, and delete a non-last vault after confirming the destructive action

### Requirement: Domain-separated workspace-bound media path signing
The system SHALL sign uploaded media URLs with a domain-separated HMAC key derived from `SECRET_KEY`, bound to a short-lived expiry window (at most 24 hours) and the target workspace's active media epoch so revoked memberships or deleted workspaces invalidate previously signed media URLs.

#### Scenario: Valid signed media request served with private security headers
- **WHEN** a client requests a signed media path `/media/s/{exp}/{sig}/workspaces/{workspace_id}/items/{item_id}/{file}` with a valid signature for an existing workspace
- **THEN** the server serves the file with `Cache-Control: private, no-transform`, `X-Content-Type-Options: nosniff`, and `Content-Security-Policy: default-src 'none'; img-src 'self'`

#### Scenario: Signed media URL invalidated when member is removed or workspace is deleted
- **WHEN** a collaborator is removed from a shared vault (or leaves the vault, or the vault is deleted), advancing or removing the workspace media epoch
- **THEN** any previously issued signed media URL for that workspace fails verification with HTTP 403 or HTTP 404

### Requirement: Trusted-proxy atomic Redis rate limiting
The system SHALL extract client IPs using `TRUSTED_PROXY_CIDRS` (ignoring spoofed `X-Forwarded-For` from untrusted peers), enforce atomic Redis rate limits with dual per-IP and per-account buckets returning HTTP `429` and `Retry-After`, and throttle auth, invite, billing, admin login, and vision endpoints.

#### Scenario: Spoofed X-Forwarded-For ignored and distributed bursts throttled
- **WHEN** an attacker rotates `X-Forwarded-For` headers across multiple Gunicorn workers targeting `/api/v1/auth/login` or `/api/v1/vision/identify`
- **THEN** the rate limiter keys on the trusted peer IP and target account identifier in shared Redis and returns HTTP `429` with `Retry-After` once the threshold is exceeded

### Requirement: Self-service password reset flow
The system SHALL provide `/api/v1/auth/forgot-password` and `/api/v1/auth/reset-password` using single-use, hashed DB tokens (`15`-`30` minute TTL), non-enumerating responses, strict rate limits, and automatic `token_version` rotation and session revocation on reset.

#### Scenario: Password reset revokes all existing sessions
- **WHEN** a user completes `POST /api/v1/auth/reset-password` with a valid single-use reset token
- **THEN** the system updates the password, rotates `token_version`, revokes all active refresh sessions, and rejects prior tokens with HTTP 401

### Requirement: TOTP MFA/2FA with mandatory admin enforcement
The system SHALL support RFC 6238 TOTP MFA (`MultiFernet`-encrypted seed and hashed single-use recovery codes) via a two-step `mfa_pending` login challenge, and SHALL require MFA enrollment for all `is_staff` and `is_superuser` accounts across `/api/v1/admin/*` and `/super-admin/`.

#### Scenario: Staff or superuser without MFA blocked from admin endpoints
- **WHEN** an `is_staff` or `is_superuser` user authenticates without an enrolled and verified MFA session
- **THEN** `/api/v1/admin/*` and `/super-admin/` deny access until TOTP MFA enrollment and challenge verification succeed

### Requirement: Immutable admin and security audit log
The system SHALL record an append-only `AuditLog` database entry and structured `security.audit` log for all Global Admin mutations, RBAC/member changes, BYOK credential updates/deletions, billing overrides, and authentication/webhook security events.

#### Scenario: Admin mutation and member role change recorded in AuditLog
- **WHEN** an operator updates a user or dedicated instance, or a vault owner changes a member role or BYOK credential
- **THEN** an immutable `AuditLog` row (actor, action, target, diff, client IP, correlation ID, UTC timestamp) is persisted atomically with the mutation
