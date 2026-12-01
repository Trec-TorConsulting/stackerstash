## ADDED Requirements

### Requirement: Safe external URL validation, encoded API paths, and fail-closed workspace isolation
The system SHALL sanitize all external URLs (`https:`/`http:` only with domain allowlists for Stripe, TCGplayer, and grading certs), encode all API path segments, fail closed to `VIEWER` on missing workspace roles, and preserve `activeWorkspaceId` on generic `403` responses.

#### Scenario: Unsafe external URL rejected before render or redirect
- **WHEN** an API payload or form contains a `javascript:`, `data:`, or untrusted `dedicated_url`, Stripe `session.url`, `tcgplayer_url`, `verification_url`, or `grounded_sources` URI
- **THEN** `sanitizeExternalUrl` rejects it, preventing `<a href>` rendering or `window.location.assign` navigation

#### Scenario: Generic 403 preserves active workspace context
- **WHEN** a `VIEWER` or non-admin triggers an HTTP `403` on an unauthorized endpoint without a `WORKSPACE_ACCESS_REVOKED` or `WORKSPACE_NOT_FOUND` error code
- **THEN** `_authorizedFetch` preserves `activeWorkspaceId` in storage and React state instead of silently falling back to the default vault

#### Scenario: Fail-closed workspace role and encoded API path parameters
- **WHEN** `getWorkspaceRole` receives `null`, `undefined`, or an unrecognized role, or an API method interpolates a route ID
- **THEN** `getWorkspaceRole` returns `"VIEWER"` and `encodePathSegment` rejects `.`/`..` and applies `encodeURIComponent`

### Requirement: Modular Settings architecture, safe BYOK hints, Stripe reconciliation, and throttled spot refresh
The system SHALL decompose `SettingsPage` into modular tab sections with loading/error states, reconcile Stripe checkout returns, omit internal Kubernetes DNS hints (`ollama.ollama.svc.cluster.local`), and restrict `POST /valuation/spots/refresh` to explicit manual clicks.

#### Scenario: Settings tabs render loading, error, and vault-isolated BYOK drafts
- **WHEN** a user switches tabs or active vaults in Settings
- **THEN** each section renders dedicated loading/retry states, hides BYOK editing from non-owners, clears unsaved credential drafts on vault change, and displays no `.svc.cluster.local` placeholder

#### Scenario: Stripe checkout return reconciliation and status banners
- **WHEN** a user returns to `/settings?tab=billing&checkout=success` or has `past_due` or `cancel_at_period_end` billing status
- **THEN** Settings polls `getBillingStatus` and `api.me` with bounded backoff, clears return params cleanly, and renders payment/cancellation alert banners

#### Scenario: Dashboard avoids mount and background spot-refresh storms
- **WHEN** `DashboardPage` mounts, the browser tab is hidden, or the device is offline
- **THEN** the client does not fire `POST /valuation/spots/refresh` automatically, polls `GET /analytics/summary` only while visible and online, and displays `realized_pnl` and accurate P&L direction
