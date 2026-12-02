# Spec Delta

## Purpose
Enforces fail-closed production configuration, `MultiFernet` credential key rotation, secret redaction in logs and HTTP error paths, `/readyz` hardening, and strict security headers and cookie flags.

## MODIFIED Requirements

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

## ADDED Requirements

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
