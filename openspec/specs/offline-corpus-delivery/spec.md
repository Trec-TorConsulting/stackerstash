# offline-corpus-delivery Specification

## Purpose

Keeps a verified, current copy of the corpus and any chosen optional packs on web and mobile devices.

## Requirements

### Requirement: Automatic background sync
Web and mobile clients SHALL check for a new corpus version at startup and on return to the foreground, at most once per configured interval, without blocking the interface.

#### Scenario: First launch
- **WHEN** the mobile app starts online with no local corpus
- **THEN** the corpus downloads in the background and offline lookup then works

#### Scenario: Offline launch
- **WHEN** the app starts offline
- **THEN** it uses the stored corpus, or continues without one

### Requirement: Verified atomic updates
Clients SHALL verify content hashes before use and SHALL switch to a new version only when every required part is complete and valid. A failure SHALL leave the previous version active.

#### Scenario: Partial download
- **WHEN** one required chunk fails to download
- **THEN** the previous version stays active and the next sync retries

#### Scenario: Hash mismatch
- **WHEN** downloaded content does not match its hash
- **THEN** it is discarded

### Requirement: Chunk contract
The chunks and fields each client reads SHALL be declared in a contract checked in CI against the built manifest.

#### Scenario: Missing chunk
- **WHEN** a client declares a chunk the build does not emit
- **THEN** CI fails

#### Scenario: Older clients
- **WHEN** a supported older client needs a retired chunk
- **THEN** the server continues to provide a compatible form for the support window

### Requirement: Published incremental updates
Each corpus release SHALL publish updates from recent prior versions. Clients SHALL apply an available update and fall back to a full download when none applies or the result fails verification.

#### Scenario: Update available
- **WHEN** a client one version behind syncs
- **THEN** it downloads the incremental update and the result matches the full version

#### Scenario: Too old
- **WHEN** no update exists for the client's version
- **THEN** the client downloads the full content

### Requirement: Indexed local storage on mobile
The mobile client SHALL store the corpus in an indexed local database.

#### Scenario: Lookup
- **WHEN** an offline lookup runs on a mid-range device
- **THEN** it meets the lookup budget in the existing mobile requirement

### Requirement: Optional pack management
Settings on web and mobile SHALL list optional packs with size and version and SHALL allow install, update and removal. Installed packs SHALL be used by offline lookup and refreshed during sync.

#### Scenario: Install
- **WHEN** a user installs a card pack
- **THEN** the pack is verified, stored and used offline

#### Scenario: Remove
- **WHEN** a user removes a pack
- **THEN** its storage is freed and vault items are unaffected

#### Scenario: Insufficient space
- **WHEN** the device lacks space
- **THEN** installation stops with a clear message

### Requirement: Core and extended bundles
The default download SHALL contain the core bundle within its size budget. Larger datasets SHALL ship as optional packs.

#### Scenario: Over budget
- **WHEN** the core bundle exceeds its budget
- **THEN** CI fails

### Requirement: Sync status
Settings SHALL show the installed corpus version, last successful sync and any current error, with a manual retry.

#### Scenario: Failed sync
- **WHEN** the last sync failed
- **THEN** settings show the error and a retry action
