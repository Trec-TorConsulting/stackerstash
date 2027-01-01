# Tasks

## 1. Backend App & Data Model

- [x] 1.1 Add `defusedxml` and `beautifulsoup4` to `backend/pyproject.toml` (if not already present) and verify `uv sync` / pytest environment imports succeed.
- [x] 1.2 Create `backend/apps/releases/` Django app (`apps.py`, `models.py`, `migrations/0001_initial.py`), register it in `INSTALLED_APPS` in `backend/config/settings.py`, and define `ReleaseSource`, `UpcomingRelease`, and `ReleaseSyncRun` models; verify `python manage.py makemigrations --check --dry-run` passes with no pending migrations.
- [x] 1.3 Add default seed definitions (`seed_release_sources` command and data migration/fixture) for U.S. Mint, Geiger Edelmetalle, Goldbacks, Scottsdale Mint, The Royal Mint, and top numismatic RSS aggregators (CoinNews.net, AgAuNEWS, CoinWeek, MintNewsBlog, Coin World) covering the top 10–15 global mints and refiners; verify running `python manage.py seed_release_sources` is idempotent.

## 2. Ingestion Adapters & Nightly Job

- [x] 2.1 Implement SSRF-safe HTTP fetcher (`PinnedSSRFSafeBackend` + response size/timeout limits) and base adapter registry in `backend/apps/releases/adapters.py`, including `rss_atom_feed` (`defusedxml` parser with producer/metal keyword tagging) and unit tests using XML fixtures (`pytest backend/tests/test_releases_adapters.py`).
- [x] 2.2 Implement dedicated HTML/schedule adapters for `us_mint_schedule`, `goldback_news`, `geiger_catalog`, `scottsdale_coming_soon`, and `royal_mint_upcoming` in `backend/apps/releases/adapters.py`; verify each parser against saved HTML fixture tests in `pytest backend/tests/test_releases_adapters.py`.
- [x] 2.3 Implement `sync_releases()` service (per-source error isolation, `(source, external_id)` upsert, automatic `upcoming` → `released` status transition, and `ReleaseSyncRun` logging), `sync_upcoming_releases` management command, and `sync_upcoming_releases_task` Celery task scheduled daily at 05:00 UTC in `CELERY_BEAT_SCHEDULE`; verify with `pytest backend/tests/test_releases_sync.py` using `respx` mocks and assert Celery Beat schedule registration.

## 3. Releases API & Coverage

- [x] 3.1 Create Django Ninja router `releases_router` in `backend/apps/releases/api.py` and mount it at `/releases` in `backend/config/api.py`: `GET /api/v1/releases` (filterable by `producer`, `status`, `category`, `search`, paginated), `GET /api/v1/releases/producers` (counts & metadata), `GET /api/v1/releases/highlights` (imminent & newly announced items), and `POST /api/v1/releases/sync` (admin-only manual trigger); verify auth, filtering, pagination, and 100% statement coverage in `pytest backend/tests/test_releases_api.py --cov=apps.releases`.

## 4. Frontend Release Radar UI

- [x] 4.1 Add release types and API client functions (`fetchReleases`, `fetchReleaseProducers`, `fetchReleaseHighlights`, `triggerReleaseSync`) in `frontend/src/lib/api.ts` and verify TypeScript compilation (`npm run typecheck` or `tsc --noEmit`).
- [x] 4.2 Build `frontend/src/pages/ReleasesPage.tsx` with producer filter chips (U.S. Mint, Geiger, Goldbacks, Top Mints), status tabs (`Upcoming`, `Recently Released`, `Announced`), metal/category filters, search bar, countdown/date badges, external source links, and a one-click "Add to Want-List" action wired to the existing Want-List API; verify with Vitest unit tests in `frontend/src/__tests__/ReleasesPage.test.tsx`.
- [x] 4.3 Register `/releases` in `frontend/src/App.tsx` and add the "Releases" navigation item and route title in `frontend/src/components/Layout.tsx`; verify navigation rendering and route resolution in frontend tests.

## 5. End-to-End Verification

- [x] 5.1 Run full backend test suite with coverage gate (`cd backend && .venv/bin/pytest --cov`) and ruff/bandit checks, and run frontend test suite + build (`cd frontend && npm test && npm run build`) to confirm zero regressions.
