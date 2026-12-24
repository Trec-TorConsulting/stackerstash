# Tasks

- [x] Build `scripts/compile_static_corpus.py` (stdlib XLSX parser, repair rules, regex/math/ref_key validation, fixture packs + SQLite/JSON bundle + SHA-256 manifest)
- [x] Run `scripts/compile_static_corpus.py` and verify 0 errors, all 667 rows compiled, and bundle size < 2 MB
- [x] Implement `backend/apps/catalog/spot_checks.py` and wire into `reference_catalog.py` (v5), `vision/services.py`, and `reference_api.py`
- [x] Add `frontend/src/lib/offlineReferenceCascade.ts`, update `frontend/src/lib/api.ts`, and render "Check your coin" panel in `ScanDetailsForm.tsx` / `ScanAddPage.tsx`
- [x] Add backend tests (`backend/tests/test_spotter_guide_and_corpus.py`) and run existing reference test suites
- [x] Add frontend tests (`frontend/src/__tests__/spotChecksAndCascade.test.tsx`) and run `tsc --noEmit` + Vitest
- [x] Verify OpenSpec artifact status
