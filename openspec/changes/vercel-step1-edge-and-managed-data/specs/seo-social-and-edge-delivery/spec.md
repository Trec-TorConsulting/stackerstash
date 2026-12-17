# Spec Delta

## ADDED Requirements

### Requirement: Vercel Edge security header parity with Nginx production policy
When `frontend/` is hosted on Vercel Edge, HTML and static asset responses SHALL emit exact parity with `frontend/nginx-security-headers.conf`: `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `COOP: same-origin`, `CORP: same-origin` (`cross-origin` on `/og-image.png`), `Permissions-Policy: camera=(self), microphone=(self), geolocation=()`, and the hardened `Content-Security-Policy` without `script-src 'unsafe-inline'`.

#### Scenario: Verification Lab microphone and Google/Apple OAuth work on Vercel Edge
- **WHEN** a browser loads `/login` or the Verification Lab route from Vercel
- **THEN** the HTML response includes `Permissions-Policy: camera=(self), microphone=(self), geolocation=()` and allows configured Google/Apple sign-in origins in `Content-Security-Policy` without granting `script-src 'unsafe-inline'`

#### Scenario: API responses retain strict locked-down policies
- **WHEN** a client requests any `/api/*` endpoint through Vercel Edge
- **THEN** the response keeps `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` and `Permissions-Policy: camera=(), microphone=(), geolocation=()` rather than inheriting HTML document policies

### Requirement: Vercel Edge preserves zero-JS SEO prerendering and crawler files
Vercel routing SHALL serve prerendered `/index.html` sub-route files (including `/`, `/features`, `/pricing`, `/security`, `/privacy`, `/terms`, `/specifications`, `/docs`, `/docs/*`, `/tools/melt`, `/tools/junk-silver`, `/tools/gsr`), `/robots.txt`, and `/sitemap.xml` directly from build output without SPA shell substitution.

#### Scenario: Crawler fetches prerendered tool page on Vercel
- **WHEN** a no-JS crawler requests `https://stackerstash.com/tools/melt` or `/docs/import-csv` on Vercel
- **THEN** Vercel returns the prerendered HTML containing the route's unique `<h1>`, canonical URL, JSON-LD, and Open Graph tags
