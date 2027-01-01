# Spec Delta

## Purpose

Provides a curated, nightly-updated catalog and user-facing release radar for upcoming and newly launched coins, paper currency, and bullion products across the U.S. Mint, Geiger Edelmetalle, Goldbacks, and top global sovereign and private mints.

## ADDED Requirements

### Requirement: Normalized Release Catalog Storage
The system SHALL persist upcoming and newly launched collectible releases in a normalized catalog with source attribution, deduplication identity, producer/mint, title, summary, metal or category tags, release date, release status (`upcoming`, `released`, `announced`), mintage limit, and external source URL.

#### Scenario: Upserting an existing release updates mutable fields without duplicating rows
- **WHEN** the sync pipeline ingests a release matching an existing source and external identifier
- **THEN** the system updates the existing record's title, release date, status, summary, mintage, or image URL without creating a duplicate entry

#### Scenario: Release status transitions as release dates pass
- **WHEN** a release has a concrete `release_date` in the past relative to the sync run date
- **THEN** the system records its status as `released` rather than `upcoming`

### Requirement: Nightly Automated Multi-Source Ingestion
The system SHALL execute a daily scheduled background job to fetch, parse, and upsert release data from configured sovereign mints, private producers, and numismatic news aggregators, and SHALL also provide a management command and admin trigger for on-demand runs.

#### Scenario: Scheduled nightly run completes across all enabled sources
- **WHEN** the daily Celery Beat schedule triggers the release sync task
- **THEN** the system fetches each enabled `ReleaseSource` in sequence, records per-source run status and item counts, and updates `last_synced_at`

#### Scenario: Single source failure does not abort the remaining sources
- **WHEN** one configured source returns an HTTP error, timeout, or malformed payload during a sync run
- **THEN** the system logs the failure on that source's sync state and continues ingesting all remaining enabled sources

### Requirement: Priority Mint and Producer Coverage
The system SHALL include pre-configured source adapters and feed definitions covering the U.S. Mint, Geiger Edelmetalle, Goldbacks, and at least 10 top global sovereign and private mints or authoritative numismatic aggregators.

#### Scenario: Seeding default release sources populates priority producers
- **WHEN** the database is initialized or the release source seed command runs
- **THEN** enabled source definitions exist for the U.S. Mint, Geiger Edelmetalle, Goldbacks, major sovereign mints (Royal Canadian Mint, The Royal Mint, Perth Mint, Austrian Mint), private refiners (PAMP Suisse, Scottsdale Mint, Germania Mint), and numismatic RSS aggregators (CoinNews.net, AgAuNEWS, CoinWeek, MintNewsBlog)

#### Scenario: Outbound sync requests enforce SSRF protection
- **WHEN** the sync pipeline fetches any external URL for a release source
- **THEN** the request executes through the pinned SSRF-safe HTTP client restricted to HTTPS/HTTP global hosts

### Requirement: Release Radar Query API
The system SHALL expose authenticated API endpoints to list, filter, search, and paginate upcoming and newly released items, plus a highlights endpoint for recent and imminent drops.

#### Scenario: Filtering releases by producer, status, and metal/category
- **WHEN** an authenticated user requests `GET /api/v1/releases?producer=us-mint&status=upcoming&category=gold`
- **THEN** the API returns a paginated list of matching releases ordered by soonest `release_date` first (with `announced` undated items sorted by discovery date)

#### Scenario: Unauthenticated access is rejected
- **WHEN** an unauthenticated request is made to `GET /api/v1/releases`
- **THEN** the API responds with HTTP 401 Unauthorized

### Requirement: Release Radar User Interface and Want-List Shortcut
The system SHALL provide a dedicated Releases section in the web application displaying filterable release cards, countdown or release-date badges, producer filters, source links, and a shortcut to add a release to the user's Want-List.

#### Scenario: Browsing upcoming releases and filtering by mint
- **WHEN** a user navigates to `/releases` and selects the "Goldbacks" or "U.S. Mint" filter chip
- **THEN** the page displays matching release cards with title, producer badge, release date or countdown, metal/category tags, and an external link to the official announcement

#### Scenario: Adding a release to Want-List from a release card
- **WHEN** a user with edit permissions clicks "Add to Want-List" on a release card
- **THEN** the system opens or submits the Want-List creation flow pre-populated with the release's title, producer, metal/category, and reference notes
