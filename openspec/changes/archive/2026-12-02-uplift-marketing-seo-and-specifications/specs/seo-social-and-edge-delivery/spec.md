# seo-social-and-edge-delivery Specification

## MODIFIED Requirements

### Requirement: Structured data JSON-LD schemas on public pages
The system SHALL escape `<` as `\u003c` inside serialized JSON-LD `<script>` tags and use safe function replacers during static HTML prerendering.

#### Scenario: Crawler inspects JSON-LD structured data on home page
- **WHEN** the `/` page HTML or rendered DOM is inspected
- **THEN** valid JSON-LD graphs parse cleanly without syntax errors and declare `Stacker Stash`, `https://stackerstash.com/`, and the tier `Offer` pricing catalog

#### Scenario: JSON-LD script breakout prevented during SSR
- **WHEN** `buildHeadTagsHtml` serializes JSON-LD containing `</script>` or `prerender.mjs` injects HTML containing `$` sequences
- **THEN** `<` is escaped as `\u003c` and `String.prototype.replace` uses replacer functions so no script breakout or `$` corruption occurs

### Requirement: Private and authenticated routes emit noindex directive
The system SHALL render a `noindex, nofollow` `NotFoundPage` for unknown routes (`*`) instead of soft-redirecting to `/login`, and disallow `/login` and `/register` in `robots.txt`.

#### Scenario: Visitor opens sign-in or invite route
- **WHEN** the router renders `/login`, `/register`, or `/invite/:token`
- **THEN** the document head includes `<meta name="robots" content="noindex, nofollow">`

#### Scenario: Unknown public route returns 404 view with noindex
- **WHEN** a visitor or crawler navigates to an unknown path such as `/nonexistent-page`
- **THEN** the app renders `NotFoundPage` with `noindex, nofollow` meta tags instead of redirecting to `/login`

### Requirement: Build-time static HTML prerendering for public routes
The system SHALL respect `VITE_SITE_MODE` when prerendering `/`, use `hydrateRoot` for prerendered DOM, omit the redirected `/specs` route from `PRERENDER_ROUTES`, and include `<lastmod>` in `sitemap.xml`.

#### Scenario: Zero-JS crawler requests public sub-route HTML
- **WHEN** an automated crawler or social unfurler fetches static HTML for `/`, `/features`, `/pricing`, `/security`, `/privacy`, or `/terms` from the built `dist/` output
- **THEN** the served HTML already contains that route's `<h1>`, descriptive body text, canonical URL, `<meta name="description">`, `og:*` tags, `twitter:*` tags, and JSON-LD before any JavaScript executes

#### Scenario: Build system executes prerender script for specifications
- **WHEN** the production build prerender script executes
- **THEN** it outputs a prerendered `dist/specifications/index.html` file containing complete semantic HTML and meta tags

#### Scenario: Prerender matches site mode and hydrates cleanly
- **WHEN** `prerender.mjs` builds static HTML and `main.tsx` mounts in the browser
- **THEN** `/` prerenders according to `VITE_SITE_MODE`, `sitemap.xml` includes `<lastmod>`, and `main.tsx` hydrates prerendered markup via `hydrateRoot`

### Requirement: Nginx security headers, compression, and cache isolation
The system SHALL emit `Strict-Transport-Security: max-age=31536000; includeSubDomains`, `Cross-Origin-Opener-Policy: same-origin`, `Cross-Origin-Resource-Policy: same-origin`, `Content-Security-Policy` (without `unsafe-inline` script/style bypasses where nonce/hash or compiled CSS allows), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, and `X-Permitted-Cross-Domain-Policies` in `frontend/nginx-security-headers.conf` and Gateway `ResponseHeaderModifier`, forward `Host`, `X-Real-IP`, `X-Forwarded-For`, and `X-Forwarded-Proto` consistently across `/api/`, `/super-admin/`, `/static/`, and `/media/` proxy blocks in `frontend/nginx.conf`, set `style-src 'self'; style-src-attr 'unsafe-inline'` in CSP, and enable `gzip_proxied any;`.

#### Scenario: Static HTML and SPA responses include HSTS, COOP, and CORP headers
- **WHEN** a browser requests `/` or any prerendered marketing route through Nginx or the Kubernetes Gateway
- **THEN** the HTTP response includes `Strict-Transport-Security`, `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy`, and `Content-Security-Policy` headers

#### Scenario: Reverse proxy forwards client IP and Host headers on all backend routes
- **WHEN** Nginx proxies `/api/`, `/super-admin/`, `/static/`, or `/media/` to `stackerstash-backend`
- **THEN** `Host`, `X-Real-IP`, `X-Forwarded-For`, and `X-Forwarded-Proto` are explicitly forwarded without dropping headers

#### Scenario: Edge server serves static crawler file vs. hashed asset
- **WHEN** Nginx serves `/sitemap.xml` or `/index.html` versus `/assets/index-*.js`
- **THEN** `/sitemap.xml` and `/index.html` carry `no-cache` revalidation headers and security headers, while `/assets/*` carries long-lived immutable cache headers alongside the same security headers

#### Scenario: Security headers enforce HSTS and cross-origin isolation
- **WHEN** Nginx serves public HTML or static assets
- **THEN** responses include HSTS, `COOP: same-origin`, `CORP: same-origin` (`cross-origin` on `/og-image.png`), and block inline `<style>` tags in CSP
