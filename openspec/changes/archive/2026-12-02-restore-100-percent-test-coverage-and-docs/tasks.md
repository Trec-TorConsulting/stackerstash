## 1. Backend, Frontend & Mobile Coverage Gates
- [x] 1.1 Restore 100% backend test coverage (from 99.63%) and enable `branch = true` in `backend/pyproject.toml`.
- [x] 1.2 Restore 100% frontend test coverage (from 99.08%) and add `branches` threshold in `frontend/vite.config.ts`.
- [x] 1.3 Fix 4 failing mobile Jest suites, add unit/integration tests for `LoginScreen`, `RegisterScreen`, `RootNavigator`, `queryClient`, `VaultManagementModal`, `ImportCsvScreen`, `GuidedScanScreen`, `SettingsScreen`, and `VaultHomeScreen` to reach 90%+ coverage, and add `coverageThreshold` to `mobile/package.json`.
- [x] 1.4 Update `scripts/security_and_coverage.sh` to pass `--fail-level WARNING` to `manage.py check --deploy` and run `mobile/` audit, `tsc --noEmit`, and Jest coverage.

## 2. Test Harness & OWASP Regression Expansion
- [x] 2.1 Refactor `frontend/src/test-setup.ts` to use `Map`-backed `localStorage` and `sessionStorage` with `afterEach` cleanup.
- [x] 2.2 Add `@types/node` to `frontend/package.json` and update `frontend/src/__tests__/marketingSeo.test.tsx` to use `import.meta.url`, validate HSTS and Nginx proxy headers, and parse JSON-LD safely.
- [x] 2.3 Add RBAC fixtures to `backend/tests/conftest.py` and expand `backend/tests/test_security_owasp.py` to test XFF rate-limit spoofing, DNS/TOCTOU/IPv6 SSRF, `X-Workspace-Id` & `VIEWER`/`EDITOR` IDORs, `/media/s/<exp>/<sig>/...` expiry/traversal, `fail_level="WARNING"`, XSS neutralization assertions, EXIF GPS stripping, Stripe HMAC verification, CORS/CSRF/OpenAPI gating, and mass assignment.

## 3. Documentation Reconciliation
- [x] 3.1 Update `README.md` and `docs/USER_GUIDE.md` to fix `/super-admin/` vs `/admin`, fix TOC anchor #6, unify `Stackers Stash` branding, document Mobile, Trading Cards, Goldbacks, Local-First OCR, all 18 BYOK providers, and Billing/Shared Vaults, and fix stale `openspec/changes/` paths.
- [x] 3.2 Update `mobile/README.md` to point production API configuration to `https://stackerstash.com`.
