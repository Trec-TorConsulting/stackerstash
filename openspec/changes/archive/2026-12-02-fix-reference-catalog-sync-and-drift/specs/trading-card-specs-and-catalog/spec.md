# trading-card-specs-and-catalog Specification

## MODIFIED Requirements

### Requirement: Tiered trading card catalog synchronization
The system SHALL synchronize all available sets from Scryfall, Pokémon TCG, and YGOProDeck without an arbitrary `[:15]` slice, enforce `resp.raise_for_status()`, send required `User-Agent`/`Accept` headers, and bound outbound response sizes.

#### Scenario: Weekly multi-franchise TCG set and checklist sync
- **WHEN** the weekly catalog sync task runs
- **THEN** the system fetches updated set indexes from configured public endpoints, validates records via Pydantic schemas, upserts into `StaticCardSpec` idempotently, and falls back cleanly to bundled fixtures on network failure

#### Scenario: Daily card population and new-release sync
- **WHEN** the daily sync task runs
- **THEN** the system updates `StaticGradingReference` card population baselines (PSA, BGS, CGC, SGC, TAG) and indexes newly launched card sets without interrupting offline lookup availability

#### Scenario: Full set catalog ingested during weekly sync
- **WHEN** `run_weekly_static_sync` fetches sets from Scryfall, Pokémon TCG, or YGOProDeck
- **THEN** it iterates over all returned sets without truncating to `[:15]` and records non-2xx HTTP responses in `ReferenceSyncLog.errors`

#### Scenario: Upstream rate limit or 5xx error surfaced
- **WHEN** an upstream card catalog API returns HTTP `429` or `503` after retries are exhausted
- **THEN** `resp.raise_for_status()` records the failure in `ReferenceSyncLog` and marks the sync `PARTIAL` or `FAILED` rather than `SUCCESS`
