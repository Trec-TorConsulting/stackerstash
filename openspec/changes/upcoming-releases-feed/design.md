# Design

## Context

Stacker Stash already runs a Django + Django Ninja backend (`backend/config/api.py`), Celery + Celery Beat scheduled jobs (`CELERY_BEAT_SCHEDULE` in `backend/config/settings.py`), an SSRF-safe HTTP client (`PinnedSSRFSafeBackend` in `backend/config/safe_http.py`), and a React + TanStack Query frontend (`frontend/src/`). See [proposal.md](./proposal.md) for the problem statement and scope.

Most sovereign mints and private bullion producers do not publish a standardized JSON API for upcoming product schedules:
- **U.S. Mint** publishes an annual HTML product schedule (`https://www.usmint.gov/learn/product-schedule/<year>`) and is heavily covered by CoinNews.net and MintNewsBlog RSS feeds.
- **Goldbacks** (`https://www.goldback.com`) publishes state/international launch roadmaps and Silverback announcements via web pages/news posts.
- **Geiger Edelmetalle** (`https://www.geiger-edelmetalle.de` / `geiger-precious-metals.com`) publishes new bars and Noah's Ark annual mintages on its catalog/news pages.
- **Top 10–15 Global Mints** (Royal Canadian Mint, The Royal Mint UK, Perth Mint, Austrian Mint, Royal Australian Mint, Monnaie de Paris, Casa de Moneda de México, South African Mint, New Zealand Mint, PAMP Suisse, Valcambi, Argor-Heraeus, Scottsdale Mint, Germania Mint) are covered reliably via direct release pages (where structured HTML exists, e.g., Scottsdale Mint Coming Soon, Royal Mint Upcoming Releases) and authoritative numismatic RSS/Atom feeds (`agaunews.com/feed/`, `coinnews.net/feed/`, `coinweek.com/feed/`, `mintnewsblog.com/feed/`, `coinworld.com/news/rss`).

## Goals / Non-Goals

**Goals:**
- Provide a resilient, fault-isolated nightly ingestion pipeline that keeps upcoming and new releases fresh without manual curation.
- Store normalized `ReleaseSource` and `UpcomingRelease` records in PostgreSQL/SQLite so the frontend reads fast, local, indexed data rather than hitting external sites on page load.
- Enforce `PinnedSSRFSafeBackend` on all outbound HTTP fetches and safe XML/HTML parsing (no `xml.etree.ElementTree` vulnerabilities flagged by `bandit`).
- Maintain 100% statement test coverage in `backend/` using mocked HTTP responses (`respx` / fixtures) so tests never depend on live external websites.

**Non-Goals:**
- Real-time minute-by-minute stock/cart-drop scraping or checkout bot automation.
- Scraping sites behind aggressive anti-bot/CAPTCHA walls (e.g., Cloudflare Turnstile); when a mint blocks direct scraping, rely on authoritative RSS aggregators or manual/curated JSON seed fallback.
- Modifying the existing `WantListItem` schema or `registry-albums-and-wantlists` spec; the UI simply reuses the existing Want-List creation endpoint.

## Decisions

### 1. Dedicated `apps.releases` Django App vs. Extending `apps.catalog`
- **Decision**: Create a dedicated `backend/apps/releases/` Django app mounted at `/api/v1/releases` in `backend/config/api.py`.
- **Rationale**: `apps.catalog` is already large (57 files) and focused on user vault items and canonical reference specimens. Release radar data is global (not tenant/vault-scoped) and has its own ingestion lifecycle (`ReleaseSource`, `UpcomingRelease`, `ReleaseSyncRun`).
- **Alternative Considered**: Adding models to `apps.catalog` — rejected to keep domain boundaries clean and migrations isolated.

### 2. Two-Tier Source Adapter Architecture (Direct Mint Scrapers + RSS/Atom Aggregators)
- **Decision**: Implement a pluggable `BaseReleaseAdapter` registry keyed by `adapter_key` on `ReleaseSource`:
  - `us_mint_schedule`: Parses `usmint.gov/learn/product-schedule/<year>` HTML table/cards for product name, release date, mint mark/program, and product URL.
  - `goldback_news`: Parses `goldback.com` news/announcements for state launches, international series, and Silverback releases, supplemented by curated roadmap entries when dates are quarter/month-only.
  - `geiger_catalog`: Parses Geiger Edelmetalle new-release / Noah's Ark listings.
  - `scottsdale_coming_soon` & `royal_mint_upcoming`: Direct HTML adapters for mints with dedicated upcoming pages.
  - `rss_atom_feed`: Generic, `defusedxml`-backed RSS 2.0 / Atom parser with keyword & producer tagging rules that maps articles from CoinNews.net, MintNewsBlog, AgAuNEWS, CoinWeek, and Coin World to canonical producer slugs (RCM, Perth Mint, Austrian Mint, PAMP, Valcambi, Germania Mint, etc.).
- **Rationale**: Direct HTML adapters give exact structured dates for key sources (US Mint, Scottsdale, Royal Mint), while RSS/Atom aggregators provide broad, low-maintenance coverage for all top 15 global mints and refiners.
- **Alternative Considered**: Headless browser (Playwright/Selenium) scraping for every mint — rejected due to container weight, memory overhead in K3S, and fragility.

### 3. Safe Parsing & SSRF Hardening
- **Decision**: Fetch all external feeds/pages using `httpx` with `PinnedSSRFSafeBackend` (from `config/safe_http.py`), strict 15s timeouts, explicit `User-Agent`, and max response size cap (e.g., 5 MB). Parse XML with `defusedxml.ElementTree` and HTML with `beautifulsoup4` (or stdlib `html.parser`).
- **Rationale**: Satisfies `bandit` security checks (`S314` / XML entity expansion) and prevents SSRF or unbounded memory allocation from compromised feeds.

### 4. Nightly Schedule & Status Lifecycle
- **Decision**: Add `sync-upcoming-releases-daily` to `CELERY_BEAT_SCHEDULE` at `crontab(minute=0, hour=5)` (05:00 UTC, right after the 03:00–04:45 UTC reference/valuation nightly jobs). During each run, any release whose `release_date` is `< today` transitions from `upcoming` to `released` (while remaining visible in "Recently Released" for 30+ days).
- **Rationale**: Aligns with existing nightly batch window and keeps the UI accurate without a separate cron job.

### 5. Frontend Placement & Want-List Integration
- **Decision**: Add `/releases` (`ReleasesPage.tsx`) under the `tools` section in `Layout.tsx` (label: `"Releases"`, icon: `Sparkles` or `CalendarClock`), plus a compact "Upcoming Drops" preview card on `DashboardPage.tsx` (optional/collapsible if empty). Each release card includes an **"Add to Want-List"** button that calls the existing `POST /api/v1/wantlist` endpoint (or opens a pre-filled quick-add modal).
- **Rationale**: Keeps the primary `core` navigation uncluttered while making the release radar easy to discover and actionable.

## Risks / Trade-offs

- **HTML Structure Drift on Mint Websites** → Mitigation: Wrap every adapter in per-source exception handling, record `last_error` and `consecutive_failures` on `ReleaseSource`, and rely on RSS/Atom aggregators as a resilient secondary signal.
- **Duplicate Coverage Across Mint Page + News Aggregators** → Mitigation: Deduplicate by `(source, external_id)` at the source level and normalize `canonical_slug` / fuzzy title+producer+date grouping in the API/UI or via a `dedup_key` so the same US Mint coin isn't listed three times.
- **100% Backend Statement Coverage Gate** → Mitigation: Keep adapter parsing functions pure and unit-tested with saved HTML/XML fixture strings and `respx` mocks, avoiding dead defensive branches.
