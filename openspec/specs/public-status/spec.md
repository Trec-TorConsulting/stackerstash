# public-status Specification

## Purpose
Shows collectors and operators whether the public Stacker Stash service is up, whether spot prices are fresh, and whether background jobs are healthy, without exposing internals.

## Requirements

### Requirement: Public status page
The system SHALL serve `/status` without authentication, with API, spot, and background-job states of operational, degraded, or outage. Spot age thresholds SHALL be 15 and 60 minutes. The page SHALL omit stack traces, hostnames, secrets, and tenant counts, and SHALL be prerendered and listed for crawlers.

#### Scenario: Visitor opens status while the API and spots are healthy
- **WHEN** an anonymous visitor opens `/status` and the newest spot snapshot is under 15 minutes old and the jobs heartbeat is fresh
- **THEN** the page shows API, spot prices, and background jobs as operational

#### Scenario: Stale spot quote is degraded
- **WHEN** the newest spot snapshot is 20 minutes old
- **THEN** the spot row shows degraded and the page does not include a database error string

#### Scenario: Status payload has no tenant data
- **WHEN** a client requests the public status JSON used by the page
- **THEN** the body contains only component state, a checked-at time, and optional public messages
