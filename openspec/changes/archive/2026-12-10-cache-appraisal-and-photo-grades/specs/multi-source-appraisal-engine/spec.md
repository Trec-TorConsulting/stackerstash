# Spec Delta

## ADDED Requirements

### Requirement: Cached AI payload still runs live market sources
The system SHALL treat a cached AI appraisal payload as the AI source only. Guides, certs, comps, and melt SHALL still run and SHALL still be preferred over the cached AI quote under the existing source order.

#### Scenario: Greysheet still runs on an AI cache hit
- **WHEN** an appraisal has a fresh cached AI payload and Greysheet credentials are configured
- **THEN** the system queries Greysheet and records that quote in the valuation audit beside the cached AI source

#### Scenario: Audit labels the AI source as a cache hit
- **WHEN** the AI payload is served from cache
- **THEN** the valuation audit records `CACHE_HIT` and does not claim a new provider call
