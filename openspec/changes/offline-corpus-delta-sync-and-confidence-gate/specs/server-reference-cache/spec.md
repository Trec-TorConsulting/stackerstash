# Spec Delta

## ADDED Requirements

### Requirement: Public CDN-cacheable immutable corpus and delta-sync endpoints
The server SHALL expose public, non-PII static corpus endpoints compatible with both Django and Vercel/R2 `api-ts/`:
- `GET /api/corpus/manifest.json` (`ETag`, `304 Not Modified`, `Cache-Control: public, max-age=300`)
- `GET /api/corpus/chunks/{name}.{sha256}.json` (allowlisted, immutable `max-age=31536000`)
- `GET /api/corpus/sqlite/{version}.sqlite.gz` (immutable compressed relational SQLite DB)
- `GET /api/corpus/deltas/{from}..{to}.json` (incremental upsert/delete patch)

#### Scenario: ETag returns 304 when manifest unchanged
- **WHEN** a client sends `GET /api/corpus/manifest.json` with a matching `If-None-Match` ETag
- **THEN** the server responds `304 Not Modified` with an empty body

#### Scenario: Invalid chunk or traversal rejected
- **WHEN** a client requests `/api/corpus/chunks/../../etc/passwd.json`
- **THEN** the server rejects the request with HTTP 404

#### Scenario: Delta patch updates client incrementally
- **WHEN** a client on bundle version `2026.12.01` fetches `/api/corpus/deltas/2026.12.01..2026.12.24.json`
- **THEN** it receives only changed/deleted rows and verifies the patch SHA-256 before updating its local store
