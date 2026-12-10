# Spec Delta

## MODIFIED Requirements

### Requirement: Grading certification and numismatic metadata cache
The system SHALL cache verified grading slab certification lookups and external numismatic catalog enrichment responses on the server so repeated lookups resolve from cache. Licensed price values, raw provider bodies, and free-text numismatic query caches (including Numista) SHALL stay scoped to the originating workspace, using full SHA-256 query keys where the lookup is free text, so another vault cannot read them. Public cert identity facts SHALL also be readable from a deployment-wide cache keyed only by grading service and cert number. That shared row SHALL contain only grade, designation, year, denomination, series or title, mint mark, and catalog number. It SHALL NOT contain price, raw JSON, workspace id, item id, user id, or photos.

#### Scenario: Repeated lookup for an already cached certification number
- **WHEN** an item or intake submission references a grading service and certification number already present in the workspace's server cache
- **THEN** the system returns the cached grade, designation, and coin metadata without making an external network request

#### Scenario: Free-text or BYOK numismatic lookup cached strictly within the originating vault
- **WHEN** Vault A executes a BYOK numismatic or cert lookup (such as a Numista query or a PCGS cert query using Vault A's BYOK key)
- **THEN** Vault B cannot read Vault A's price, raw provider body, or Numista query cache

#### Scenario: Second vault reads identity only
- **WHEN** Vault A has successfully looked up a PCGS cert and Vault B later looks up the same cert number without a PCGS token
- **THEN** Vault B receives grade and identity facts from the shared cache and does not receive Vault A's price-guide value

#### Scenario: Verification URL is not a shared identity row
- **WHEN** a lookup returns only a verification URL
- **THEN** the system does not write a shared identity row

#### Scenario: Shared row expires
- **WHEN** a shared identity row is older than 30 days
- **THEN** it is not returned and the next authorized lookup may refresh it
