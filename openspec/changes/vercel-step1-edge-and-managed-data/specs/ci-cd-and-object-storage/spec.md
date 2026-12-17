# Spec Delta

## ADDED Requirements

### Requirement: Explicit S3/R2 storage dependencies in backend packaging
`backend/pyproject.toml` and `backend/uv.lock` SHALL explicitly declare `django-storages[s3]` and `boto3` so `MEDIA_STORAGE_BACKEND=s3` against Cloudflare R2 (`AWS_S3_ENDPOINT_URL`, `signature_version=s3v4`, `querystring_expire=300`) works cleanly in every container and CI environment without manual package installation.

#### Scenario: Production backend boots in R2 S3 mode
- **WHEN** `MEDIA_STORAGE_BACKEND=s3` and R2 credentials are configured on startup
- **THEN** Django initializes `storages.backends.s3.S3Storage` without `ModuleNotFoundError` and signed `/media/s/...` requests redirect (HTTP `302`) to presigned R2 URLs

### Requirement: Presigned direct-to-R2 uploads bypass Vercel 4.5 MB request limits
The backend SHALL expose authenticated presigned upload-ticket and finalize endpoints for item photos up to `25 MB` per upload so web and mobile clients upload raw image bytes directly to a private Cloudflare R2 quarantine prefix without passing payloads through Vercel's `4.5 MB` serverless body limit, while enforcing full raster validation, EXIF/GPS stripping, and thumbnail generation on finalize.

#### Scenario: Large 18 MB RAW-converted or multi-photo HEIC upload succeeds behind Vercel
- **WHEN** an authenticated collector uploads a `18 MB` HEIC or multi-photo batch via Vercel Edge
- **THEN** the client requests a scoped R2 presigned `PUT` ticket, uploads directly to R2 (`200`), and calls the finalize endpoint which validates raster headers/pixels, strips EXIF/GPS PII, generates thumbnails, and promotes the asset to `workspaces/<ws_id>/...`

#### Scenario: Unfinalized or oversized direct upload is rejected and cleaned up
- **WHEN** a client attempts to finalize an object key outside its authorized upload ticket, exceeding `25 MB`, or containing disguised HTML/SVG bytes
- **THEN** the finalize endpoint rejects the request with HTTP `400` or `403`, deletes the staged R2 object, and writes no database record

### Requirement: Managed Neon Postgres and Upstash Redis TLS connection contract
Production environments SHALL connect to Neon PostgreSQL with `sslmode=require` (pooled `DATABASE_URL` with `CONN_MAX_AGE=0` and `DISABLE_SERVER_SIDE_CURSORS=True` via `DB_DISABLE_SERVER_SIDE_CURSORS` for PgBouncer transaction poolers, plus unpooled `DIRECT_DATABASE_URL` for migrations) and Upstash Redis over TLS (`rediss://`), while local development MUST default to SQLite/Compose when `DATABASE_URL` is unset.

#### Scenario: Schema migrations and pooled queries run safely against Neon
- **WHEN** an operator runs migrations via `DIRECT_DATABASE_URL` and runtime queries hit pooled `DATABASE_URL` with `DB_DISABLE_SERVER_SIDE_CURSORS=true`
- **THEN** DDL migrations execute over a direct TLS session and pooled runtime queries execute with `CONN_MAX_AGE=0` without PgBouncer named-cursor errors

#### Scenario: Local developer workflow remains isolated from Neon
- **WHEN** a developer runs `manage.py runserver` or `docker compose up` locally without cloud credentials
- **THEN** Django uses local SQLite or Compose Postgres/Redis and never touches production Neon or R2

### Requirement: Automated K3s-to-Neon and R2 state migration verification
K3s-to-Neon/R2 cutover tooling SHALL pause K3s background writers (`stackerstash-worker`, `stackerstash-beat`), extract `FIELD_ENCRYPTION_KEY(S)` from `stackerstash-secrets`, verify `93`-table row-count parity and Fernet decryption of every `ProviderCredential` and encrypted seller-ID row, and audit that every `ItemPhoto` `image` and `thumbnail` resolves in Cloudflare R2 (`--verify-db`).

#### Scenario: Database migration verifies all 93 tables and Fernet secrets
- **WHEN** the cutover script exports/restores K3s Postgres state into Neon with `FIELD_ENCRYPTION_KEY(S)` extracted from `stackerstash-secrets`
- **THEN** all `93` tables match source row counts and every `ProviderCredential` and encrypted dealer seller-ID row decrypts without error before DNS cutover

#### Scenario: Media sync audit confirms zero broken R2 object references
- **WHEN** the media migration command runs with `--verify-db` after `rclone sync` to Cloudflare R2
- **THEN** every `ItemPhoto` `image` and `thumbnail` key is verified present in the target R2 bucket with zero missing objects
