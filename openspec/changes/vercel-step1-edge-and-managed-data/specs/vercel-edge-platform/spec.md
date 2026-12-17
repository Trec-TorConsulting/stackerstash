# Spec Delta

## Purpose

Defines Vercel Edge hosting for the Stacker Stash web frontend, Strangler Fig upstream proxy routing to the legacy API, build-time manifest/CSP generation, and cost-KPI quota governance across free and paid tiers.

## ADDED Requirements

### Requirement: Vercel Edge static build and SPA routing
The system SHALL build and deploy `frontend/` on Vercel using the existing Vite + prerender pipeline (`npm run build`), redirect `/specs` permanently (HTTP `301`) to `/specifications`, serve prerendered HTML for public routes, and fall back unmatched non-file paths to `/index.html` without intercepting `/api/*`, `/media/*`, `/static/*`, `/super-admin/*`, or `/.well-known/*`.

#### Scenario: Static prerendered marketing route served on Vercel Edge
- **WHEN** a crawler or user requests `/pricing` or `/tools/melt` on Vercel
- **THEN** Vercel serves the prerendered static HTML with `Cache-Control: public, max-age=0, must-revalidate` and security headers

#### Scenario: Legacy specs alias redirects permanently
- **WHEN** a client requests `/specs`
- **THEN** Vercel Edge responds with HTTP `301` redirecting to `/specifications`

### Requirement: Immutable asset caching and PWA service-worker isolation
The system SHALL configure Vercel Edge headers so `/assets/*` carries `Cache-Control: public, max-age=31536000, immutable`, while `/sw.js`, `/registerSW.js`, `/manifest.webmanifest`, `/robots.txt`, `/sitemap.xml`, and `*.html` carry `no-cache, must-revalidate` (plus `no-store` on service-worker scripts) and `/og-image.png` emits `Cross-Origin-Resource-Policy: cross-origin`.

#### Scenario: Service worker script never cached stale at edge
- **WHEN** a browser fetches `/sw.js` or `/registerSW.js` from Vercel
- **THEN** the response includes `Cache-Control: no-cache, no-store, must-revalidate` and `X-Content-Type-Options: nosniff`

#### Scenario: Social preview image allows cross-origin unfurling
- **WHEN** Slack, Discord, or X fetches `/og-image.png`
- **THEN** the response includes `Cross-Origin-Resource-Policy: cross-origin` while HTML routes keep `same-origin`

### Requirement: Build-time well-known manifest and CSP media-origin injection
The Vercel build step SHALL generate `.well-known/apple-app-site-association` (from `APPLE_TEAM_ID`), `.well-known/assetlinks.json` (from `ANDROID_CERT_SHA256`), and CSP `img-src` media origins (from `MEDIA_IMG_ORIGINS`) into the build output so Vercel serves them with `application/json` and accurate CSP without Nginx entrypoint scripts.

#### Scenario: Mobile universal links resolve from Vercel Edge
- **WHEN** `APPLE_TEAM_ID` and `ANDROID_CERT_SHA256` are configured in Vercel build environment variables and iOS/Android fetches `/.well-known/apple-app-site-association` or `/.well-known/assetlinks.json`
- **THEN** Vercel serves valid JSON manifests with `Content-Type: application/json` and `Cache-Control: no-cache, must-revalidate`

#### Scenario: Configured R2 media origin permitted in document CSP
- **WHEN** `MEDIA_IMG_ORIGINS` is set to the R2 media origin during Vercel build
- **THEN** the deployed HTML response header `Content-Security-Policy` includes that origin in `img-src`

### Requirement: Strangler Fig upstream proxy and internal probe blocking
During incremental migration, Vercel Edge rewrites SHALL proxy `/api/:path*`, `/media/:path*`, `/static/:path*`, and `/super-admin/:path*` to `LEGACY_API_ORIGIN`, preserve `Host`/`X-Forwarded-Proto`/`X-Forwarded-For` semantics, gate `/super-admin/*` via operator access policy, and return HTTP `404` for public requests to `/healthz`, `/readyz`, and `/metrics`.

#### Scenario: API and signed media paths proxy transparently to Django
- **WHEN** the web or mobile client calls `/api/v1/catalog/items` or `/media/s/<exp>/<sig>/...` before a route slice is migrated
- **THEN** Vercel Edge proxies the request to `LEGACY_API_ORIGIN` and returns the upstream response status, headers, and redirect without exposing internal cluster hostnames

#### Scenario: Public internet blocked from internal diagnostics
- **WHEN** an external client requests `/healthz`, `/readyz`, or `/metrics` on `stackerstash.com`
- **THEN** Vercel Edge returns HTTP `404` without forwarding to the backend

### Requirement: Free-tier cost baseline and automated quota alerts
The Step 1 platform deployment SHALL start on free-tier-capable allowances (Vercel Hobby for preview/non-commercial staging, Vercel Pro `$20/mo` only when commercial production traffic begins, Neon Free, Upstash Free, Cloudflare R2 Free `10 GB`), enforce billing/usage warning alerts at `75%` of each quota, and support upgrading any single tier via environment variables without code changes.

#### Scenario: Usage approaches free-tier threshold
- **WHEN** Neon compute hours, Upstash monthly commands, Cloudflare R2 storage/operations, or Vercel Fast Data Transfer reaches `75%` of its active plan allowance
- **THEN** platform billing/usage alerts notify the operator with the matching upgrade runbook threshold before service throttling occurs
