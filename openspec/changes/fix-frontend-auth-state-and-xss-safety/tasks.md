## 1. URL Safety & Auth Flow Hardening
- [ ] 1.1 Create `frontend/src/lib/urlSafety.ts` with `sanitizeExternalUrl(raw, allowedHosts?)` and `getSafeNextPath(rawNext)` (rejecting `javascript:`, `data:`, backslashes, control chars, and cross-origin URLs).
- [ ] 1.2 Apply `sanitizeExternalUrl` to `SettingsPage` (`dedicated_url`, Stripe `session.url` with `checkout.stripe.com`/`billing.stripe.com`), `AdminPortalPage` (`dedicated_url` wrapped in `<form>`), `ValuationBreakdownCard` (`verification_url`, `grounded_sources`), `CardSpecsCard` (`tcgplayer_url` with `tcgplayer.com`, `TAG` cert URL), and `ItemDetailPage` (`certInfo.url`).
- [ ] 1.3 Harden `AuthPage.tsx` (`getSafeNextPath`, sync `mode` across `/login` <-> `/register`, apply `minLength={8}` only on register, add `role="alert"` on error banner) and `InviteAcceptPage.tsx` (inner `encodeURIComponent(token)`, pass email via `location.state`, distinguish 404/410 vs 5xx with Retry).

## 2. API Client, Workspace Isolation & Fail-Closed RBAC
- [ ] 2.1 Add `encodePathSegment(seg)` in `frontend/src/lib/api.ts` and apply it to all 25+ dynamic path interpolations.
- [ ] 2.2 Add request timeouts (`AbortSignal.timeout` composed with caller signal), non-JSON/empty-body guards, and `{ auth: false, workspace: false }` for `login`, `register`, and unauthenticated `previewInvite`.
- [ ] 2.3 Stop generic `403` responses in `_authorizedFetch` from clearing `activeWorkspaceId`; only clear and resync on `WORKSPACE_ACCESS_REVOKED` / `WORKSPACE_NOT_FOUND`.
- [ ] 2.4 Wire `401` handling and `window.addEventListener("storage", ...)` in `App.tsx` to purge token, `activeWorkspaceId`, React Query cache, IndexedDB, and PWA Cache Storage across tabs.
- [ ] 2.5 Update `getWorkspaceRole` in `api.ts` and `workspaceContext.tsx` to fail closed (`"VIEWER"`) when `ws` or `ws.role` is missing.

## 3. Settings Refactor, BYOK Cleanup & Stripe Reconciliation
- [ ] 3.1 Decompose `frontend/src/pages/SettingsPage.tsx` into `ProfileSecuritySection`, `VaultsManagementSection`, `VaultSharingSection`, `BillingPlansSection`, and `ByokCredentialsSection` with dedicated loading/error/retry states.
- [ ] 3.2 Replace `OLLAMA_URL` `"http://ollama.ollama.svc.cluster.local:11434"` hint with `"https://ollama.yourdomain.com"`, hide Ollama in multi-tenant SaaS mode, reset `drafts` on `activeWorkspaceId` change, trim submitted keys, and confirm BYOK key deletion via `ConfirmDialog`.
- [ ] 3.3 Hide or disable `API Keys (BYOK)` tab for non-owners, separate Owned vs Shared vault totals, and update `VaultSwitcher.tsx:199` and `ImportWizardModal.tsx:194` links to `/settings?tab=billing`.
- [ ] 3.4 Implement Stripe checkout return reconciliation (`?checkout=success|canceled`), `past_due`/`unpaid`/`trialing`/`cancel_at_period_end` alert banners with `current_period_end`, and non-mutating `handleSelectTab`.

## 4. Dashboard Spot Throttling & Verification
- [ ] 4.1 Remove mount `POST /valuation/spots/refresh` and background `setInterval` from `frontend/src/pages/DashboardPage.tsx`; use `refetchIntervalInBackground: false` on `GET /analytics/summary`, scope query key by `activeWorkspaceId`, fix `<TrendingDown />` & empty-string P&L handling, and display `realized_pnl`.
- [ ] 4.2 Add Vitest unit tests for `urlSafety.ts`, `encodePathSegment`, `403` workspace preservation, fail-closed `getWorkspaceRole`, Stripe return reconciliation, and Dashboard spot-refresh throttling.
