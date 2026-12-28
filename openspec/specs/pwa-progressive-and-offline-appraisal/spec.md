# pwa-progressive-and-offline-appraisal Specification

## Purpose
Delivers a non-blocking progressive appraisal experience and offline PWA caching so collectors can trigger deep multi-source appraisals without UI freezes and inspect cached valuations, specs, and photos without connectivity.

## Requirements

### Requirement: Non-blocking progressive appraisal execution
The system SHALL return an immediate response from `POST /valuation/items/{id}/appraise` after refreshing live melt value and enqueueing/running deep enrichment, exposing an `AppraisalJob` status endpoint (`GET /valuation/jobs/{job_id}`) with per-step progress.

#### Scenario: Triggering Appraise Now from ItemDetailPage
- **WHEN** a user clicks "Appraise Now"
- **THEN** the UI immediately updates the melt value (if applicable) and shows a live, non-blocking step progress banner (e.g., Spot Melt, Specs, Price Guides, Comps, AI Analysis) while polling job completion

#### Scenario: Navigating away during an active appraisal
- **WHEN** a user triggers an appraisal and navigates to another page before deep enrichment finishes
- **THEN** the appraisal continues running on the server and updates the item and `ValuationHistory` upon completion

### Requirement: Idempotent active-job deduplication
The system SHALL prevent duplicate concurrent appraisal jobs for the same item by returning the active job ID if an appraisal is already in progress.

#### Scenario: Double-clicking Appraise Now
- **WHEN** a second `POST /valuation/items/{id}/appraise` request arrives while an appraisal job for that item is `PENDING` or `RUNNING`
- **THEN** the system returns the existing active job instead of spawning a duplicate run

### Requirement: Offline PWA coin-show cache
The system SHALL await cache and IndexedDB purging on logout, purge caches on expired or `401` auth failure, namespace Workbox and IndexedDB keys by `userId + workspaceId`, and never cache opaque `status: 0` responses.

#### Scenario: Viewing an appraised coin offline at a coin show
- **WHEN** the user opens a previously viewed item while the device has no network connectivity
- **THEN** the PWA renders the cached item details, "Why It's Valued Here" breakdown, specs, and photos with an offline indicator, and disables "Appraise Now" until connectivity returns

#### Scenario: Expired or 401 session purges offline vault caches
- **WHEN** `api.me()` fails on startup due to an expired or revoked token
- **THEN** the client clears `authToken` and `activeWorkspaceId`, awaits `purgeClientVaultCaches()`, and leaves zero cached vault items or media in IndexedDB or Workbox Cache Storage

#### Scenario: Logout awaits full cache purge before completing
- **WHEN** a user triggers `handleLogout()`
- **THEN** `purgeClientVaultCaches()` is awaited to completion alongside `queryClient.clear()` so subsequent logins on the same device cannot read prior tenant data

#### Scenario: Workbox excludes opaque responses and namespaces by user and workspace
- **WHEN** Workbox caches an API or media response
- **THEN** only HTTP `200` responses are cached (`statuses: [200]`) and cache keys include both user and workspace identifiers

### Requirement: iOS PWA standalone viewport lock and stationary navigation
The system SHALL detect standalone PWA mode accurately in `usePwaInstall`, clear consumed `BeforeInstallPromptEvent` references, lazy-load authenticated routes with `React.lazy`, and ship with zero `cross-spawn`/`glob`/`minimatch` CVEs.

#### Scenario: Standalone iOS launch with safe-area insets
- **WHEN** a user opens the app on an iOS device in Safari or as an installed Home Screen PWA
- **THEN** the viewport occupies the full screen with `viewport-fit=cover`, status bar styling adapts to safe-area insets, and top and bottom app chrome clears device notches and home indicators

#### Scenario: Inertia scrolling without elastic window bounce or floating nav jitter
- **WHEN** a user scrolls a catalog view or dashboard with inertial flick gestures on iOS
- **THEN** the document does not elastic rubber-band or pan horizontally, and the mobile bottom navigation remains fixed at the bottom with hardware compositing

#### Scenario: Public landing bundle excludes authenticated page chunks
- **WHEN** an unauthenticated visitor loads `/`
- **THEN** `AdminPortalPage`, `ScanAddPage`, `SettingsPage`, and `CollectionPage` are split into separate `React.lazy` chunks and not downloaded in the initial landing bundle

### Requirement: Live Web PWA offline reference cascade with valid categories and vault-cache isolation
`ScanAddPage` SHALL invoke `runLocalReferenceCascade()` against the SHA-256-synced IndexedDB corpus covering all normalized tables, SHALL emit only valid `CollectionItem.Category` values (never `"BULLION"`), SHALL integrate `BarcodeDetector` plus optional lazy-loaded WASM OCR, and SHALL keep non-PII public corpus storage separate from `purgeClientVaultCaches()`.

#### Scenario: Local cascade never emits invalid BULLION category
- **WHEN** `runLocalReferenceCascade()` matches a PAMP Suisse 100g bar or silver round offline
- **THEN** it returns `category: "BAR"` or `"ROUND"` (never `"BULLION"`) so saving passes API validation

#### Scenario: Logout purges vault caches without deleting public static corpus
- **WHEN** a user logs out or receives HTTP 401 on Web PWA
- **THEN** all user/vault/draft/POS IndexedDB stores are wiped immediately while the non-PII public static corpus remains cached

### Requirement: Live Offline Scan Precheck on Web and Mobile
Web and Mobile scan flows SHALL expose offline precheck helpers combining cached corpus chunks with installed TCG/Sports packs and invoke them during live scan review to surface instant local matches and spot-checks.

#### Scenario: Offline coin-show scan resolves locally
- **WHEN** a user scans with cached corpus data while offline or in fast-local mode
- **THEN** local cascade matches, spot-checks, and PMD alerts appear immediately without requiring network Vision AI
