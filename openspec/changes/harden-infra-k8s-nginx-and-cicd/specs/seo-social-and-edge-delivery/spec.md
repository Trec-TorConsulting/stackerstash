# seo-social-and-edge-delivery Delta Specification

## MODIFIED Requirements

### Requirement: Nginx security headers, compression, and cache isolation
The system SHALL emit `Strict-Transport-Security: max-age=31536000; includeSubDomains`, `Cross-Origin-Opener-Policy: same-origin`, `Cross-Origin-Resource-Policy: same-origin`, `Content-Security-Policy` (without `unsafe-inline` script/style bypasses where nonce/hash or compiled CSS allows), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, and `Referrer-Policy` in `frontend/nginx-security-headers.conf` and Gateway `ResponseHeaderModifier`, and forward `Host`, `X-Real-IP`, `X-Forwarded-For`, and `X-Forwarded-Proto` consistently across `/api/`, `/super-admin/`, `/static/`, and `/media/` proxy blocks in `frontend/nginx.conf`.

#### Scenario: Static HTML and SPA responses include HSTS, COOP, and CORP headers
- **WHEN** a browser requests `/` or any prerendered marketing route through Nginx or the Kubernetes Gateway
- **THEN** the HTTP response includes `Strict-Transport-Security`, `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy`, and `Content-Security-Policy` headers

#### Scenario: Reverse proxy forwards client IP and Host headers on all backend routes
- **WHEN** Nginx proxies `/api/`, `/super-admin/`, `/static/`, or `/media/` to `stackerstash-backend`
- **THEN** `Host`, `X-Real-IP`, `X-Forwarded-For`, and `X-Forwarded-Proto` are explicitly forwarded without dropping headers

#### Scenario: Edge server serves static crawler file vs. hashed asset
- **WHEN** Nginx serves `/sitemap.xml` or `/index.html` versus `/assets/index-*.js`
- **THEN** `/sitemap.xml` and `/index.html` carry `no-cache` revalidation headers and security headers, while `/assets/*` carries long-lived immutable cache headers alongside the same security headers
