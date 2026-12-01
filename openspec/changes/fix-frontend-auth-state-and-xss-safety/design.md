## Context
Audit Pods 6 and 7A uncovered interconnected client-side security and state-integrity issues across `frontend/src/lib/api.ts`, `workspaceContext.tsx`, `AuthPage.tsx`, `DashboardPage.tsx`, `AdminPortalPage.tsx`, and the 1,709-LOC `SettingsPage.tsx`.

## Goals / Non-Goals
- **Goals:**
  - Eliminate `javascript:` URI / open-redirect vectors across all external links, Stripe redirects, and `next` query paths.
  - Prevent client-side path traversal in `api.ts` via strict `encodePathSegment`.
  - Guarantee fail-closed RBAC (`"VIEWER"` default) and stop generic `403` responses from corrupting `activeWorkspaceId`.
  - Break up `SettingsPage.tsx` into maintainable sections with proper query states, Stripe return reconciliation, and clean BYOK defaults.
  - Eliminate Dashboard mount/background `POST /valuation/spots/refresh` storms.
- **Non-Goals:**
  - Migrating web JWT auth to HttpOnly cookies in this change (tracked separately if backend cookie-auth is scheduled; this change hardens `401` teardown, cross-tab `storage` sync, and client cache purging).

## Decisions
1. **Shared `frontend/src/lib/urlSafety.ts`:**
   - `sanitizeExternalUrl(raw, allowedHosts?)`: parses via `new URL(raw.trim())`, requires `https:` (or `http:` only when no `allowedHosts` and explicitly permitted; `https:` strictly required when `allowedHosts` is provided such as `["checkout.stripe.com", "billing.stripe.com"]` or `["tcgplayer.com"]`).
   - `getSafeNextPath(rawNext)` in `AuthPage.tsx`: rejects `\` and ASCII control characters `[\x00-\x1f\x7f]`, parses against `window.location.origin`, asserts `parsed.origin === window.location.origin`, and blocks `/login` or `/register` loops.
2. **API Client Hardening (`frontend/src/lib/api.ts`):**
   - Add `encodePathSegment(seg: string)` rejecting empty, `.`, `..` and returning `encodeURIComponent(seg)`.
   - Add `AbortSignal.timeout(30_000)` (120_000 for uploads) composed with caller `signal`, plus empty-body/non-JSON response guards.
   - Pass `{ auth: false, workspace: false }` on `login`, `register`, and unauthenticated `previewInvite`.
   - On `403`, inspect structured `error.code`: only clear `activeWorkspaceId` and trigger `refreshUserSession()` when `code === "WORKSPACE_ACCESS_REVOKED"` or `"WORKSPACE_NOT_FOUND"`.
   - On `401`, emit an `authEvents` logout/expired signal so `App.tsx` clears `activeWorkspaceId`, React Query, IndexedDB, and Cache Storage across all tabs via `window.addEventListener("storage", ...)`.
3. **Fail-Closed RBAC (`api.ts:154-174`, `workspaceContext.tsx`):**
   - `getWorkspaceRole(ws)` returns `ws.role` only when explicitly `"OWNER" | "EDITOR" | "VIEWER"`, otherwise `"VIEWER"`.
4. **Settings Decomposition & Stripe Reconciliation:**
   - Extract `frontend/src/components/settings/{ProfileSecuritySection,VaultsManagementSection,VaultSharingSection,BillingPlansSection,ByokCredentialsSection}.tsx`.
   - Replace `OLLAMA_URL` hint `"http://ollama.ollama.svc.cluster.local:11434"` with `"https://ollama.yourdomain.com"` and hide Ollama fields when `billingStatus?.enforce_tiers !== false`.
   - Update `VaultSwitcher.tsx:199` and `ImportWizardModal.tsx:194` to `/settings?tab=billing` and support `?checkout=success|canceled` polling in `BillingPlansSection`.
5. **Dashboard Spot Throttling (`DashboardPage.tsx`):**
   - Remove `useEffect` mount `refreshSpots.mutate()` and `setInterval`; use `useQuery({ queryKey: ["portfolio-summary", activeWorkspaceId], refetchInterval: SPOT_AUTO_REFRESH_MS, refetchIntervalInBackground: false })`.

## Risks / Trade-offs
- Splitting `SettingsPage.tsx` touches existing Settings tests; keep exported component props clean and preserve existing `data-testid` / accessible labels so test suites remain straightforward to update.
