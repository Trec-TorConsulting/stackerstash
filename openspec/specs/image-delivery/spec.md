# image-delivery Specification

## Purpose
Defines how photos are derived, described, cached, and served so web and mobile clients load fast and consistently, including on slow connections.

## Requirements

### Requirement: Responsive image variants
The system SHALL generate WebP variants of every stored photo at 320px, 720px and 1080px longest edge (never upscaling), plus a blur placeholder of at most 2KB, with all metadata stripped. Variants SHALL be regenerated whenever the photo's pixels change.

#### Scenario: Upload produces all variants
- **WHEN** a photo is uploaded or imported
- **THEN** the 320, 720 and 1080 variants and the placeholder exist and are exposed in the photo API response

#### Scenario: Small source is not upscaled
- **WHEN** the source's longest edge is 500px
- **THEN** variants larger than 500px are omitted or identical to the source size, never enlarged

#### Scenario: Edit regenerates variants
- **WHEN** a photo is re-cropped or re-oriented
- **THEN** all variants and the placeholder are regenerated and the old files are removed after commit

#### Scenario: Thumbnail byte budget
- **WHEN** a 320px or 720px variant is generated
- **THEN** its encoded size is at most 40KB for the 320px tier and encoding quality is lowered stepwise to stay within budget where visual quality remains acceptable

### Requirement: Backfill of existing photos
The system SHALL provide an idempotent, resumable backfill that generates missing variants and placeholders for existing photos, with a dry-run mode.

#### Scenario: Backfill is idempotent
- **WHEN** the backfill runs twice
- **THEN** the second run reports zero photos processed

### Requirement: Size-appropriate loading on clients
Clients SHALL request the smallest variant that satisfies the rendered size and device pixel ratio, show the blur placeholder until the image loads, and reserve layout space to avoid layout shift. Off-screen images SHALL load lazily.

#### Scenario: Grid uses small variant
- **WHEN** a vault grid renders cards under 360 CSS pixels wide
- **THEN** the client requests the 320 or 720 variant, never the 1080 or original

#### Scenario: Detail view progressive load
- **WHEN** an item detail opens
- **THEN** the already-cached smaller variant or placeholder is shown immediately and replaced by the 1080 variant when loaded

#### Scenario: Data saver
- **WHEN** the device is on a metered/slow connection or data saver is enabled
- **THEN** the client caps requests at the 720 variant unless the user explicitly opens full resolution

### Requirement: Stable, long-lived caching
Media responses SHALL be cacheable across URL re-signing: the cache identity of an asset SHALL stay stable for a given asset version, responses SHALL carry long-lived `immutable` caching, and validators (ETag) SHALL allow conditional revalidation. A changed asset SHALL receive a new identity.

#### Scenario: Re-signed URL reuses cache
- **WHEN** a client previously downloaded an asset and the signed URL has since rotated
- **THEN** the client serves the asset from its cache without re-downloading the bytes

#### Scenario: Edited photo is not stale
- **WHEN** a photo is replaced
- **THEN** clients receive a new asset identity and never display the old pixels

#### Scenario: Conditional request
- **WHEN** a client sends a matching validator
- **THEN** the server or CDN responds 304 with no body

### Requirement: Access control and delivery path
Signed-URL access control, workspace isolation and expiry SHALL be preserved. Delivery SHALL work from S3-compatible storage directly or through a CDN without proxying bytes through the application server, and an expired or invalid signature SHALL fail with 403.

#### Scenario: Another workspace cannot fetch media
- **WHEN** a request presents a signature for a different workspace's path
- **THEN** the system returns 403

#### Scenario: Bytes bypass the app server
- **WHEN** S3 storage is configured
- **THEN** media requests are redirected or served by storage/CDN rather than streamed by the application

### Requirement: Failure resilience and observability
Clients SHALL show a fallback when an image fails and recover from an expired signature automatically. The system SHALL record metrics for bytes served per variant, cache hit ratio and variant-generation failures; variant generation failure SHALL NOT fail the photo save.

#### Scenario: Variant generation fails
- **WHEN** variant encoding raises an error during upload
- **THEN** the original photo is saved, the failure is logged and counted, and clients fall back to the best available variant

#### Scenario: Expired signature recovery
- **WHEN** an image request fails with an expired signature
- **THEN** the client refreshes URLs once (cooldown-bounded) and retries without user action
