# Spec Delta

## Purpose

Establishes the Vercel-native TypeScript API workspace (`api-ts/` and shared packages) with full Neon 93-table schema parity, bit-for-bit Django cryptographic compatibility, identical middleware/error contracts, and SSRF-safe HTTP/rate-limiting primitives.

## ADDED Requirements

### Requirement: Same-repo TypeScript API workspace for Vercel Fluid Compute
The repository SHALL provide a pnpm/Turborepo workspace (`api-ts/`, `packages/db`, `packages/crypto`, `packages/contracts`, `packages/domain`) deploying `api-ts/` as Vercel Serverless Functions using Hono and `@hono/zod-openapi` well under Vercel's `250 MB` bundle ceiling while keeping `backend/`, `frontend/`, and `mobile/` intact.

#### Scenario: TypeScript API bundles cleanly for Vercel Functions
- **WHEN** `api-ts/` is built and packaged for Vercel deployment
- **THEN** the unzipped function bundle size stays well below `250 MB` and exposes `/api/v1/*` routes without affecting existing `backend/` or `mobile/` builds

### Requirement: Non-destructive Drizzle ORM parity across all 93 Django tables
`packages/db` SHALL define a Drizzle ORM schema mirroring all `93` PostgreSQL tables, foreign keys, indexes, enums, and unique constraints across the `17` Django apps using serverless-compatible Neon connections (`@neondatabase/serverless`) and zero destructive column renames while Django coexists.

#### Scenario: Drizzle schema matches migrated Neon PostgreSQL catalog
- **WHEN** Drizzle introspection/schema-diff runs against a freshly migrated Neon staging branch
- **THEN** zero unexpected table, column, type, or constraint mismatches are reported across all `93` models

### Requirement: Django PBKDF2 password hash parity
`packages/crypto` SHALL verify and generate Django-formatted `pbkdf2_sha256$<iterations>$<salt>$<base64_hash>` password strings using constant-time comparison so existing users authenticate without password resets or re-hashing disruption.

#### Scenario: Existing Django user signs in through TypeScript API
- **WHEN** an account created in Django with a `pbkdf2_sha256$...` password hash submits credentials to the TypeScript crypto verifier
- **THEN** verification succeeds for the valid password and rejects invalid passwords in constant time

### Requirement: MultiFernet BYOK and sensitive blob compatibility
`packages/crypto` SHALL implement RFC/Fernet-compatible AES-128-CBC + HMAC-SHA256 encryption, `MultiFernet` decryption/rotation across `FIELD_ENCRYPTION_KEYS`, and startup key validation identical to Django's `apps.accounts.crypto` for both string BYOK keys and binary seller-ID payloads.

#### Scenario: Stored BYOK credentials decrypt across runtimes
- **WHEN** Django encrypts any of the `20` BYOK provider credentials or seller-ID payloads using `FIELD_ENCRYPTION_KEYS`
- **THEN** `packages/crypto` decrypts the exact plaintext under both primary and rotated secondary keys, and vice versa

### Requirement: JWT kid-rotation and signed media v2 parity
`packages/crypto` SHALL sign and verify `HS256` JWTs with `kid` headers (`JWT_SIGNING_KEYS`), `iss=stackerstash`, `aud=stackerstash-api`, `15m` access TTL, and `30d` rotating `stackerstash_refresh` cookies, AND implement `stackerstash.media.v2` coarse-1-hour-bucket HMAC-SHA256 media URL signing/verification with workspace `media_key_version` and path-traversal rejection.

#### Scenario: Tokens and signed media URLs interoperate seamlessly during Strangler Fig
- **WHEN** Django issues an access JWT or `/media/s/<exp>/<sig>/workspaces/<ws_id>/...` URL and a subsequent request routes to `api-ts/`
- **THEN** `api-ts/` accepts valid tokens and media signatures, rejects expired/tampered/traversed requests, and echoes valid rotation keys

### Requirement: Exact API middleware, exception, and security header contract
`api-ts/` middleware SHALL normalize trailing slashes on the `9` legacy prefixes, return `404` on `/api/v1/docs` and `/openapi.json` in production, propagate `X-Request-ID`, redact secrets in JSON logs, emit API security headers (`CSP: default-src 'none'; frame-ancestors 'none'`, `Permissions-Policy` closed, `Cache-Control: no-store` except `/api/v1/public/spots`, `X-Robots-Tag` on `/public/*`), and preserve `429`, `402`, and `409` error codes.

#### Scenario: Production OpenAPI docs hidden and domain exceptions preserve contract
- **WHEN** production mode is enabled and a client requests `/api/v1/docs`, or triggers `PlanLimitExceeded` / `HoldPeriodActive` / `RateLimitExceeded`
- **THEN** `/api/v1/docs` returns `404`, domain exceptions emit exact HTTP `402`/`409`/`429` JSON payloads and headers, and API responses exclude HTML document `Permissions-Policy` permissions

### Requirement: DNS-pinned SSRF protection and Upstash REST rate limiting
`api-ts/` SHALL implement DNS-pinned outbound HTTP validation (`safeHttp`) blocking private/loopback/CGNAT/link-local/IPv6-mapped metadata IPs across redirects for `OLLAMA_URL` (`2 MB` cap, `OLLAMA_ALLOWED_HOSTS` fail-closed) and remote CSV photo imports (`5 MB` cap, image MIME check), alongside Upstash REST sliding-window rate limiting and trusted-proxy IP extraction (`TRUSTED_PROXY_CIDRS`).

#### Scenario: SSRF target or spoofed X-Forwarded-For blocked in TypeScript API
- **WHEN** an attacker supplies `http://169.254.169.254/` in `OLLAMA_URL` or spoofs `X-Forwarded-For` from an untrusted source IP
- **THEN** `safeHttp` rejects the outbound target before connecting and rate limiting ignores the untrusted forwarded IP
