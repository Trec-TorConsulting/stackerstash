## ADDED Requirements

### Requirement: Live Offline Scan Precheck on Web and Mobile
Web and Mobile scan flows SHALL expose offline precheck helpers combining cached corpus chunks with installed TCG/Sports packs and invoke them during live scan review to surface instant local matches and spot-checks.

#### Scenario: Offline coin-show scan resolves locally
- **WHEN** a user scans with cached corpus data while offline or in fast-local mode
- **THEN** local cascade matches, spot-checks, and PMD alerts appear immediately without requiring network Vision AI
