# Proposal

## Why

Collectors and stackers currently have to monitor dozens of sovereign mint calendars, private refiner announcements, and numismatic news sites separately to catch upcoming coin drops, new Goldback state/Silverback series, and limited bullion releases before they sell out. Adding a dedicated, nightly-updated **Upcoming & New Releases** section inside Stacker Stash gives users a single, curated release radar across the U.S. Mint, Geiger Edelmetalle, Goldbacks, and the top global sovereign and private mints.

## What Changes

- Add a backend release aggregation domain (`apps.releases` or release models/services within `apps.catalog`) that stores normalized upcoming and newly launched coin, currency, and bullion release entries with producer/mint metadata, release dates, metal/category tags, mintage/status, image/source URLs, and deduplication keys.
- Add a nightly Celery Beat job (`sync-upcoming-releases-daily`, e.g., 05:00 UTC) plus a manual Django management command (`sync_upcoming_releases`) and admin trigger to fetch, parse, normalize, and upsert release data from curated internet sources:
  - **U.S. Mint**: Official `usmint.gov/learn/product-schedule/<year>` HTML schedule plus CoinNews.net / MintNewsBlog RSS feeds for dates, mintages, and privy/commemorative details.
  - **Geiger Edelmetalle**: Official `geiger-edelmetalle.de` / `geiger-precious-metals.com` new-release pages & Noah's Ark / Geiger Original updates.
  - **Goldbacks**: Official `goldback.com` announcements/roadmap (state series launches, international series, annual Silverback releases).
  - **Top 10–15 Global Mints & Producers**: Curated adapter/feed coverage for Royal Canadian Mint, The Royal Mint (UK), Perth Mint, Austrian Mint (Münze Österreich), Royal Australian Mint, Monnaie de Paris, Casa de Moneda de México, South African Mint, New Zealand Mint, PAMP Suisse, Valcambi, Argor-Heraeus, Scottsdale Mint, and Germania Mint—combining direct mint release pages with high-signal numismatic RSS aggregators (`agaunews.com/feed/`, `coinnews.net/feed/`, `coinweek.com/feed/`, `mintnewsblog.com/feed/`, `coinworld.com/news/rss`).
- Expose authenticated read/filter API endpoints under `/api/v1/releases` (list with filters by mint/producer, category/metal, status `upcoming`/`released`/`announced`, date range, and search; plus a lightweight dashboard highlight endpoint and an admin manual-sync trigger).
- Add a new **Releases** (`/releases`) page in the React frontend (and sidebar navigation entry under Tools) featuring filterable release cards, countdown/release-date badges, "New & Notable" highlights, producer filter chips, direct external source links, and a one-click **"Add to Want-List"** shortcut that pre-fills the existing Want-List modal/API.

## Capabilities

### New Capabilities
- `upcoming-releases`: Nightly-synced, multi-source upcoming and new bullion/coin/currency release catalog, filtering API, and release radar UI covering the U.S. Mint, Geiger Edelmetalle, Goldbacks, and top global sovereign and private mints.

### Modified Capabilities
<!-- No existing capability requirements are modified. Want-List integration reuses the existing Want-List creation flow without changing registry-albums-and-wantlists requirements. -->

## Impact

- **Backend**: New Django app or catalog module (`backend/apps/releases/`), database migration for `ReleaseSource` and `UpcomingRelease` models, `PinnedSSRFSafeBackend` HTTP fetching, safe RSS/Atom/HTML parsers, Celery Beat schedule entry in `backend/config/settings.py`, router mount in `backend/config/api.py`, and 100% statement-covered pytest suite.
- **Frontend**: New `ReleasesPage.tsx`, route `/releases` in `frontend/src/App.tsx`, navigation item in `frontend/src/components/Layout.tsx`, API client helpers in `frontend/src/lib/api.ts`, and Vitest unit tests.
- **Dependencies**: Potentially `defusedxml` (for bandit-safe RSS/Atom XML parsing) and `beautifulsoup4` (for resilient HTML schedule parsing) in `backend/pyproject.toml`, or Python stdlib `html.parser` + `defusedxml`.
- **Operations**: Nightly Celery Beat task runs inside existing worker/beat deployment; outbound network requests use `PinnedSSRFSafeBackend` with an explicit host allowlist and per-source fault isolation.
