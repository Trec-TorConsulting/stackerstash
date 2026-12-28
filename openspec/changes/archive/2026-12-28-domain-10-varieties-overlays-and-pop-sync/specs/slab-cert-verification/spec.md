## ADDED Requirements

### Requirement: Multi-Service Population Sync Tracking
`sync_cert_populations` SHALL expose a reusable `sync_slab_cert_populations()` function covering `PCGS`, `NGC`, `CACG`, and `ANACS` certs and recording population, population-higher, and sync timestamp updates non-destructively.

#### Scenario: Scheduled sync updates multi-service slabs
- **WHEN** `sync_slab_cert_populations(limit=25)` executes
- **THEN** eligible slabs across supported grading services are processed without clobbering existing values on upstream failure
