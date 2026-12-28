## ADDED Requirements

### Requirement: Inverted Token Index for Static Numismatic Matching
`match_static_reference()` SHALL index its version-keyed numismatic snapshot using token and series-anchor posting lists, precompiled keyword regexes, and O(1) year range pre-filtering while preserving deterministic match parity.

#### Scenario: Cold-cache matching stays fast across 9,000+ specs
- **WHEN** 300 distinct numismatic, refiner, and world queries run against the warmed snapshot without Redis match cache hits
- **THEN** matching completes in under 2 seconds and resolves identical canonical keys
