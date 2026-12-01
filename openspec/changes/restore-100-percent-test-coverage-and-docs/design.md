## Context
Pod 9 and Pod 10 found coverage regressions (backend 99.63%, frontend 99.08%), 4 failing mobile Jest suites with 0% coverage on auth/navigation, OWASP test blind spots, `test-setup.ts` global state leaks, and widespread documentation drift.

## Goals / Non-Goals
- **Goals:**
  - Restore 100% backend and 100% frontend coverage (with branch thresholds) and raise mobile Jest coverage to >=90% with 0 failing suites.
  - Eliminate `test-setup.ts` cross-test `localStorage` leaks and harden `marketingSeo.test.tsx`.
  - Expand `test_security_owasp.py` to cover all Pod 10 OWASP blind spots.
  - Reconcile `README.md`, `docs/USER_GUIDE.md`, and `mobile/README.md` with live code.
- **Non-Goals:**
  - Setting up external GitHub Actions runners or Kubernetes cluster manifests (only `scripts/security_and_coverage.sh`, tests, and docs are in scope).

## Decisions
1. **Quality Gate & Coverage Enforcement:**
   - Enable `branch = true` in `backend/pyproject.toml`, add `branches` threshold in `frontend/vite.config.ts`, add `coverageThreshold` (`lines >= 90`) in `mobile/package.json`, and update `scripts/security_and_coverage.sh` with `--fail-level WARNING` and a `mobile/` stage.
2. **Test Harness Fixes:**
   - Replace `{}`-backed `localStorage` in `frontend/src/test-setup.ts` with `new Map<string, string>()` implementing `Storage` (`length`, `key(index)`), add `sessionStorage`, and clear both + `cleanup()` in `afterEach`.
   - Add `@types/node` to `frontend/package.json` and resolve `FRONTEND_DIR` via `fileURLToPath(new URL("../..", import.meta.url))` in `marketingSeo.test.tsx`.
3. **Mobile Jest Suite Overhaul:**
   - Fix the 4 failing suites (`api.test.ts`, `vault.test.tsx`, `scan.test.tsx`, etc.) using schema-aligned fixtures (`grading_service: "NONE"`, `PAPER`/`BAR`/`ROUND`, `q`, `https://` URLs) and add suites for `LoginScreen`, `RegisterScreen`, `RootNavigator`, and `queryClient`.
4. **OWASP Suite & Documentation:**
   - Add RBAC fixtures (`editor_user`, `viewer_user`, `global_admin`) in `backend/tests/conftest.py` and expand `test_security_owasp.py` across A01–A10.
   - Update `README.md`, `docs/USER_GUIDE.md`, and `mobile/README.md` to eliminate all Pod 10 drift items.

## Risks / Trade-offs
- Enabling `branch = true` in `backend/pyproject.toml` may surface previously uncovered error branches; ensure all new/existing branches are covered to keep the 100% gate green.
