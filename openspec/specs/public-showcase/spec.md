# public-showcase Specification

## Purpose
Provides unlisted public showcase galleries for sharing selected vault items without exposing private cost basis or location data.

## Requirements

### Requirement: Public and unlisted showcase link management
The system SHALL allow vault Owners and Editors to create, configure, pause, and revoke shareable showcase links (`/s/<slug>`) scoped to an entire vault, a specific container, or a tag, enforcing Free-tier limits (1 active showcase) and Plus+ unlimited showcases.

#### Scenario: Creating an unlisted showcase for a container
- **WHEN** a vault Owner creates a showcase scoped to container `"Dansco 7070"` with `show_cost_basis=false` and `mask_cert_numbers=true`
- **THEN** the system generates a cryptographically random slug and serves the read-only gallery at `/s/<slug>`

### Requirement: Server-enforced privacy redaction and cert masking
The public showcase API (`GET /api/v1/public/showcases/<slug>`) SHALL unconditionally strip container `location_notes` and owner PII, omit `purchase_price`/`sold_price` unless `show_cost_basis=true`, omit `market_value` when `show_market_value=false`, and mask `cert_number` to `****XXXX` when `mask_cert_numbers=true`.

#### Scenario: Public visitor fetches redacted showcase JSON
- **WHEN** an unauthenticated visitor requests `GET /api/v1/public/showcases/<slug>` where `show_cost_basis=false` and `mask_cert_numbers=true`
- **THEN** the JSON response contains item titles, photos, grades, and masked cert numbers (`****4821`), and omits `purchase_price`, `location_notes`, and container paths

### Requirement: Signed media delivery and inquiry relay
The public showcase endpoint SHALL serve item thumbnails and photos using expiring HMAC-signed `/media/s/...` URLs and optionally allow visitors to submit an anonymized "Inquire / Make Offer" message relayed to the vault Owner without exposing the Owner's email address.

#### Scenario: Visitor submits a showcase offer inquiry
- **WHEN** a visitor submits an inquiry on a showcase item with `allow_inquiries=true`
- **THEN** the system rate-limits the request, relays the message to the vault Owner via email/notification, and never exposes the Owner's email to the visitor
