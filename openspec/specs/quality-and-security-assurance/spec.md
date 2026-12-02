# quality-and-security-assurance Specification

## Purpose
Establishes enforced `100%` line, statement, and function test coverage gates across backend and frontend codebases, closes OWASP Top 10 application vulnerabilities (SSRF, CSV formula injection, and strict image upload validation), and automates OWASP Top 10 regression tests alongside static and dependency security scanning.

## Requirements

### Requirement: Enforced 100 percent backend and frontend test coverage gates
The system SHALL configure automated code-coverage instrumentation across both the backend test suite and frontend test suite, failing test execution whenever statement, line, or function coverage drops below `100%` (excluding database migrations and framework entrypoint boilerplate).

#### Scenario: Backend test suite enforces 100 percent coverage
- **WHEN** the backend test runner runs with coverage enforcement enabled
- **THEN** all backend application modules and configuration code execute to `100%` line/statement coverage and any drop below `100%` fails the run

#### Scenario: Frontend test suite enforces 100 percent coverage
- **WHEN** the frontend test runner runs with coverage enforcement enabled
- **THEN** all pages, components, hooks, and client library utilities execute to `100%` line, statement, and function coverage and any drop below `100%` fails the run

### Requirement: Complete coverage of untested frontend pages, components, and client utilities
The frontend test suite SHALL include dedicated unit and component tests covering application routing, navigation shell, containers management, interactive crop/rotate editor, PWA install hook, footer, and API client error/header handling.

#### Scenario: Untested UI modules exercised across all user paths
- **WHEN** frontend tests execute for application routing, sidebar/mobile layout, containers CRUD, crop/rotate modal, PWA install prompt, footer, and API fetch error handling
- **THEN** all UI branches (including `401` token clearing, `403`/network errors, offline fallbacks, and responsive navigation) are asserted and pass

### Requirement: SSRF protection for remote CSV photo imports
When importing photos from remote URLs during CSV migration, the system SHALL block non-HTTP(S) schemes, connect via a DNS-pinned transport that validates every resolved IP (`ip.is_global` after unpacking `ipv4_mapped`), re-validate every redirect hop, pre-check `Content-Type: image/*` (excluding SVG), and abort downloads exceeding `5 MB`.

#### Scenario: Internal or cloud-metadata URL blocked during CSV photo import
- **WHEN** a CSV import row specifies a photo URL targeting `http://127.0.0.1/...`, `http://169.254.169.254/latest/meta-data/`, `http://10.0.0.5/...`, or `file:///etc/passwd`
- **THEN** the importer refuses the outbound request, skips attaching any photo, and records a non-fatal warning on the import result

#### Scenario: Oversized remote response rejected during streaming
- **WHEN** a remote image URL responds with more than `5 MB` of data
- **THEN** the importer aborts reading the stream without buffering the oversized payload and logs a warning

#### Scenario: DNS rebinding and CGNAT/IPv6 targets blocked during CSV photo import
- **WHEN** a CSV import row specifies a photo URL resolving to `100.64.0.1` (CGNAT), `fd00:ec2::254`, `[::ffff:169.254.169.254]`, or a domain attempting TTL=0 DNS rebinding
- **THEN** the DNS-pinned transport rejects the non-global IP or pins the validated public IP at socket connection time, skips attaching any photo, and records a non-fatal warning

#### Scenario: Non-image Content-Type or oversized response rejected before buffering
- **WHEN** a remote photo URL responds with `Content-Type: text/html` or `image/svg+xml`, or streams more than `5 MB`
- **THEN** the importer aborts the stream before buffering the body and records a warning

### Requirement: CSV formula injection neutralization on export
When exporting collection items as CSV, the system SHALL neutralize string cell values beginning with spreadsheet formula trigger characters (`=`, `+`, `-`, `@`, tab, or carriage return) while preserving numeric and empty values intact.

#### Scenario: Malicious formula payload neutralized in CSV export
- **WHEN** an item has a title or note such as `=cmd|' /C calc'!A0` or `+SUM(1,2)` and the user downloads the CSV export
- **THEN** the exported CSV cell is prefixed safely so spreadsheet applications treat it as literal text rather than an executable formula

### Requirement: Strict raster image upload validation and size bounds
When uploading an item photo, the system SHALL enforce a maximum upload payload limit, verify that the uploaded bytes decode as a valid raster image (`JPEG`, `PNG`, `WebP`, `HEIC`/`HEIF`), reject malformed, HTML, SVG, or executable payloads with HTTP `400` without storing unverified files, and strip all EXIF, GPS location, XMP, and comment metadata from stored images and thumbnails at rest.

#### Scenario: Disguised HTML or SVG payload rejected on photo upload
- **WHEN** an authenticated user uploads an HTML script or SVG document renamed to `evil.jpg` to `/api/v1/catalog/items/{item_id}/photos`
- **THEN** the server rejects the upload with HTTP 400 and writes no file to media storage

#### Scenario: EXIF GPS coordinates and camera metadata stripped at rest
- **WHEN** an authenticated user uploads a photo containing EXIF GPS latitude/longitude coordinates or device serial metadata
- **THEN** the processed image and thumbnail saved to media storage contain zero EXIF GPS or camera metadata tags

### Requirement: Automated OWASP Top 10 security regression test suite
The backend test suite SHALL include an automated OWASP Top 10 security test suite verifying access control isolation (`A01`), encryption & secret redaction (`A02`), injection/traversal/formula safety (`A03`), input/quota bounds (`A04`), production misconfiguration guards (`A05`), authentication/JWT validation & password-change revocation (`A07`), integrity & serialization (`A08`), error/secret log hygiene (`A09`), and SSRF controls including `OLLAMA_URL` (`A10`).

#### Scenario: OWASP Top 10 suite validates cross-tenant, JWT, injection, and SSRF controls
- **WHEN** the security regression suite executes
- **THEN** cross-tenant access, unsigned/expired/tampered/revoked JWTs, inactive user tokens, SQLi/XSS/CSV-formula/path-traversal payloads, fail-closed missing production secrets, and SSRF targets (both CSV photo imports and `OLLAMA_URL`) are all blocked with expected HTTP `4xx` responses

### Requirement: Repeatable static and dependency security scanning
The project SHALL provide automated static security analysis, dependency vulnerability auditing, and production deployment configuration verification runnable via a single repeatable check command.

#### Scenario: Local security and coverage suite verifies zero high-severity issues
- **WHEN** an engineer runs the project security and coverage verification runner
- **THEN** static Python SAST checks, Python/Node dependency audits, Django deployment checks, and both `100%` coverage test suites execute and fail on any unaddressed violation or vulnerability

### Requirement: SSRF protection and response sanitization for Ollama BYOK URLs
The system SHALL normalize `OLLAMA_URL` (stripping trailing dots, rejecting paths/queries/fragments, and restricting ports), default `OLLAMA_ALLOWED_HOSTS` to empty when `DEBUG=False`, execute requests over a DNS-pinned transport with `follow_redirects=False` and `trust_env=False`, cap responses at `2 MB`, and return opaque error messages.

#### Scenario: Cloud metadata or cluster service URL rejected on Ollama credential save and execution
- **WHEN** a vault owner attempts to save `http://169.254.169.254/latest/meta-data` or `http://postgresql.postgresql.svc.cluster.local:5432` as `OLLAMA_URL` (or triggers identification with a disallowed host)
- **THEN** the system rejects the URL with HTTP 400 on save and refuses to send any outbound HTTP request during identification or auto-sort

#### Scenario: Non-JSON or error responses from Ollama do not leak raw upstream bodies
- **WHEN** a configured Ollama endpoint returns an HTTP error or non-JSON body during Vision AI identification
- **THEN** the recorded provider error reports only the sanitized status/reason without echoing raw upstream response content to the client

#### Scenario: Trailing-dot, alternate IP, CGNAT, or query-fragment injection rejected for OLLAMA_URL
- **WHEN** a user saves or invokes `OLLAMA_URL` with `http://metadata.google.internal.`, `http://2852039166`, `http://100.64.0.1:11434`, `http://127.0.0.1:6379` (in production), or `https://ollama.example.com/?#`
- **THEN** `validate_ollama_url` or the DNS-pinned transport rejects the request and no outbound connection is made to internal or non-allowlisted hosts/ports

#### Scenario: Unbounded Ollama response capped and raw socket errors suppressed
- **WHEN** an Ollama endpoint returns a body exceeding `2 MB` or raises a connection/TLS error
- **THEN** the client aborts streaming at `2 MB` and returns an opaque `"Ollama provider unavailable"` error without leaking internal hostnames, ports, or upstream bodies

### Requirement: Vision and CSV import payload bounds and row error safety
The system SHALL enforce maximum file count and per-file byte limits on `/api/v1/vision/identify` and CSV import endpoints (`/import/csv`, `/import/preview`, `/import/mapped`), validate choice fields on `/import/csv`, and catch duplicate `cert_number` constraint conflicts as structured row errors instead of HTTP 500.

#### Scenario: Oversized file or excessive file count rejected on Vision identify or CSV import
- **WHEN** a client uploads more than 4 files or a file exceeding `10 MB` to `/api/v1/vision/identify` or uploads a CSV file exceeding `10 MB` to any CSV import endpoint
- **THEN** the server rejects the request with HTTP 400 before buffering unbounded payloads

#### Scenario: Duplicate cert_number in CSV import recorded as row error instead of HTTP 500
- **WHEN** an uploaded CSV contains a `cert_number` that already exists in the active workspace or repeats within the same CSV
- **THEN** the importer catches the conflict, records a row-level error in `errors`, and completes the response with HTTP 200 instead of raising an unhandled `IntegrityError`

### Requirement: Authentication and invitation endpoint rate limiting
The system SHALL enforce cache-backed rate limiting on authentication (`/auth/login`, `/auth/register`, `/auth/change-password`, `/auth/me` DELETE) and invitation preview/acceptance endpoints (`/auth/invites/{token}`) to prevent brute-force credential and token guessing.

#### Scenario: Repeated failed login or password verification throttled with HTTP 429
- **WHEN** a client exceeds the configured attempt threshold on `/api/v1/auth/login`, `/api/v1/auth/change-password`, or `/api/v1/auth/me` (DELETE) within the rate-limit window
- **THEN** the server rejects subsequent attempts during the cooldown window with HTTP 429

### Requirement: In-flight security headers, PostgreSQL TLS options, and production OpenAPI gating
The system SHALL default `DJANGO_DEBUG` to `false`, fail startup when production secrets, `ALLOWED_HOSTS` (without `*`), `https://` CORS/CSRF/APP_BASE_URL, or PostgreSQL TLS (`DB_SSLMODE=require`, `CONN_HEALTH_CHECKS=True`) are missing, apply defensive security headers (`CSP`, `Permissions-Policy`, `Cache-Control: no-store`) early in middleware, and harden session/CSRF cookies.

#### Scenario: Authenticated API responses include no-store cache headers and production hides OpenAPI docs
- **WHEN** `DJANGO_DEBUG` is `false` and a client requests `/api/v1/catalog/items` or `/api/v1/docs`
- **THEN** API responses include `Cache-Control: no-store` and `Referrer-Policy: strict-origin-when-cross-origin`, and unauthenticated requests to `/api/v1/docs` or `/api/v1/openapi.json` return HTTP 404

#### Scenario: Missing production secrets or wildcard ALLOWED_HOSTS fails startup
- **WHEN** `DJANGO_DEBUG` is `false` and `DJANGO_SECRET_KEY` is weak/missing, `DJANGO_ALLOWED_HOSTS` contains `*`, or `CORS_ALLOWED_ORIGINS`/`DATABASE_URL` is unset
- **THEN** Django raises `RuntimeError` during settings initialization and refuses to boot in an insecure state

#### Scenario: Early middleware responses include security headers and hardened cookie flags
- **WHEN** any request hits `/api/*` or `/super-admin/` (including early `4xx`/`5xx` middleware short-circuits)
- **THEN** responses include `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Cache-Control: no-store` on `/api/*`, and `HttpOnly`/`SameSite=Strict` session cookies

### Requirement: Strict cert_number validation and URL encoding for grading APIs
The system SHALL validate `cert_number` against `^[A-Za-z0-9.-]{3,32}$` and percent-encode path segments with `urllib.parse.quote(..., safe="")` before calling PCGS/PSA APIs or constructing cert verification URLs.

#### Scenario: Path traversal or query injection in cert_number rejected before external request
- **WHEN** a user or OCR/LLM candidate supplies `cert_number` containing `../`, `?`, `#`, or whitespace for a PCGS or PSA lookup
- **THEN** the system rejects the malformed `cert_number` before issuing any authenticated HTTP request to `api.pcgs.com` or `api.psacard.com`

### Requirement: MultiFernet credential key rotation and startup validation
The system SHALL support `FIELD_ENCRYPTION_KEYS` via `cryptography.fernet.MultiFernet`, validate all configured keys at startup, and provide a `rotate_provider_credentials` management command to re-encrypt stored BYOK secrets without downtime.

#### Scenario: Retired encryption key continues decrypting until rotated
- **WHEN** an operator prepends a new primary key to `FIELD_ENCRYPTION_KEYS` and runs `manage.py rotate_provider_credentials`
- **THEN** existing credentials decrypt seamlessly via `MultiFernet` and are re-encrypted under the new primary key before the old key is retired

### Requirement: Log and header secret redaction for external provider keys
The system SHALL transmit Gemini keys via `x-goog-api-key` headers rather than URL query strings, set `httpx`/`httpcore` loggers to `WARNING`, and apply a global logging filter and error sanitizer that redacts API keys (`?key=`, `?t=`, `x-goog-api-key`, `Authorization`, `AIza`, `gsk_`, `sk-`).

#### Scenario: Gemini and PriceCharting errors never log plaintext BYOK keys
- **WHEN** an outbound Gemini or PriceCharting HTTP call succeeds or raises `httpx.HTTPStatusError`
- **THEN** no plaintext API key appears in `INFO`/`WARNING`/`ERROR` logs or sanitized error messages

### Requirement: Hardened /readyz readiness endpoint and signed media bounds
The system SHALL log `/readyz` DB/Redis errors server-side while returning generic `"service unavailable"` responses, use a pooled Redis client with short-TTL memoization and `Cache-Control: no-store`, bound signed media `exp` to `\d{1,12}`, and support independent `MEDIA_SIGNING_KEYS`.

#### Scenario: Unauthenticated /readyz failure hides internal exception details
- **WHEN** PostgreSQL or Redis is unreachable and an unauthenticated client requests `GET /readyz`
- **THEN** the endpoint returns HTTP `503` with `{"status": "error", "detail": "service unavailable"}` and `Cache-Control: no-store` without exposing hostnames, IPs, or driver exceptions

### Requirement: Restored 100% web/backend coverage, 90%+ mobile coverage, and clean test harnesses
The system SHALL enforce 100% backend and 100% frontend coverage with branch thresholds, achieve 90%+ mobile Jest coverage with all suites passing, isolate `localStorage`/`sessionStorage` per test in `test-setup.ts`, and include `mobile/` and `--fail-level WARNING` in `security_and_coverage.sh`.

#### Scenario: Coverage gates and mobile Jest suites pass cleanly
- **WHEN** `scripts/security_and_coverage.sh` executes
- **THEN** backend achieves 100% coverage, frontend achieves 100% coverage, mobile Jest passes all suites at >=90% coverage, and `manage.py check --deploy --fail-level WARNING` exits 0

#### Scenario: Isolated Storage mocks and hardened SEO/Nginx tests
- **WHEN** Vitest runs `frontend/src/test-setup.ts` and `marketingSeo.test.tsx`
- **THEN** `localStorage` and `sessionStorage` use `Map` backing cleared in `afterEach` (preventing `toString` prototype leaks), and `marketingSeo.test.tsx` validates HSTS, Nginx proxy headers, and JSON-LD without `@ts-expect-error`

### Requirement: Comprehensive OWASP regression coverage in test_security_owasp.py
The system SHALL verify trusted-proxy rate limiting, DNS/TOCTOU/IPv6 SSRF defenses, `X-Workspace-Id` and `VIEWER`/`EDITOR` RBAC isolation, signed `/media/s/<exp>/<sig>/...` expiry/traversal, EXIF GPS stripping, Stripe HMAC verification, CORS/CSRF/OpenAPI gating, and mass-assignment rejection.

#### Scenario: Expanded OWASP suite catches bypasses and regressions
- **WHEN** `pytest backend/tests/test_security_owasp.py` runs
- **THEN** all adversarial checks for XFF spoofing, `OLLAMA_URL` DNS SSRF, TOCTOU DNS rebinding, RBAC IDOR, XSS assertions, EXIF GPS stripping, Stripe HMAC, and mass assignment pass
