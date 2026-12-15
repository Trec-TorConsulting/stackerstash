# seo-social-and-edge-delivery Specification

## Purpose
Defines technical SEO metadata, build-time static HTML prerendering, crawler discovery files, Open Graph and Twitter/X social card previews, share controls, and production Nginx security, caching, and PWA fallback isolation for `stackerstash.com`.

## Requirements

### Requirement: Base HTML and per-route SEO metadata management
The frontend SHALL define complete baseline metadata in `index.html` and dynamically update `document.title`, `<meta name="description">`, `<meta name="robots">`, and `<link rel="canonical">` across every route using `https://stackerstash.com` canonical URLs, including `/specifications`.

#### Scenario: Navigating between public landing routes updates head metadata
- **WHEN** a user or client-side router navigates from `/` to `/pricing` or `/security`
- **THEN** the document `<title>`, `<meta name="description">`, and `<link rel="canonical">` update immediately to match the active route's `https://stackerstash.com` URL

#### Scenario: Collector views specifications page metadata
- **WHEN** a visitor navigates to `/specifications`
- **THEN** the document head updates with title "Technical Specifications — Stacker Stash", canonical URL `https://stackerstash.com/specifications`, and structured data schemas

### Requirement: Private and authenticated routes emit noindex directive
The system SHALL render a `noindex, nofollow` `NotFoundPage` for unknown routes (`*`) instead of soft-redirecting to `/login`, and disallow `/login` and `/register` in `robots.txt`.

#### Scenario: Visitor opens sign-in or invite route
- **WHEN** the router renders `/login`, `/register`, or `/invite/:token`
- **THEN** the document head includes `<meta name="robots" content="noindex, nofollow">`

#### Scenario: Unknown public route returns 404 view with noindex
- **WHEN** a visitor or crawler navigates to an unknown path such as `/nonexistent-page`
- **THEN** the app renders `NotFoundPage` with `noindex, nofollow` meta tags instead of redirecting to `/login`

### Requirement: Structured data JSON-LD schemas on public pages
The system SHALL escape `<` as `\u003c` inside serialized JSON-LD `<script>` tags and use safe function replacers during static HTML prerendering.

#### Scenario: Crawler inspects JSON-LD structured data on home page
- **WHEN** the `/` page HTML or rendered DOM is inspected
- **THEN** valid JSON-LD graphs parse cleanly without syntax errors and declare `Stacker Stash`, `https://stackerstash.com/`, and the tier `Offer` pricing catalog

#### Scenario: JSON-LD script breakout prevented during SSR
- **WHEN** `buildHeadTagsHtml` serializes JSON-LD containing `</script>` or `prerender.mjs` injects HTML containing `$` sequences
- **THEN** `<` is escaped as `\u003c` and `String.prototype.replace` uses replacer functions so no script breakout or `$` corruption occurs

### Requirement: Build-time static HTML prerendering for public routes
The system SHALL respect `VITE_SITE_MODE` when prerendering `/`, use `hydrateRoot` for prerendered DOM, omit the redirected `/specs` route from `PRERENDER_ROUTES`, include `<lastmod>` in `sitemap.xml`, and prerender `/docs` plus every help article path.

#### Scenario: Zero-JS crawler requests public sub-route HTML
- **WHEN** an automated crawler or social unfurler fetches static HTML for `/`, `/features`, `/pricing`, `/security`, `/privacy`, `/terms`, or `/docs` from the built `dist/` output
- **THEN** the served HTML already contains that route's `<h1>`, descriptive body text, canonical URL, `<meta name="description">`, `og:*` tags, `twitter:*` tags, and JSON-LD before any JavaScript executes

#### Scenario: Build system executes prerender script for specifications
- **WHEN** the production build prerender script executes
- **THEN** it outputs a prerendered `dist/specifications/index.html` file containing complete semantic HTML and meta tags

#### Scenario: Prerender matches site mode and hydrates cleanly
- **WHEN** `prerender.mjs` builds static HTML and `main.tsx` mounts in the browser
- **THEN** `/` prerenders according to `VITE_SITE_MODE`, `sitemap.xml` includes `<lastmod>`, and `main.tsx` hydrates prerendered markup via `hydrateRoot`

#### Scenario: Help articles are present without JavaScript
- **WHEN** a crawler fetches the prerendered HTML for a help article path
- **THEN** the HTML contains that article's heading, steps, and screenshot alt text

### Requirement: Robots directives and XML sitemap generation
The frontend build SHALL serve `/robots.txt` allowing indexing of public marketing routes and `/docs` while disallowing private and backend paths (`/api/`, `/super-admin/`, `/media/`, `/invite/`, `/settings`, `/admin`, `/collection`, `/scan`, `/containers`, `/items/`), and serve `/sitemap.xml` listing all canonical public URLs including `/specifications`, `/docs`, and every help article.

#### Scenario: Search crawler fetches robots.txt and sitemap.xml
- **WHEN** a crawler requests `https://stackerstash.com/robots.txt` or `https://stackerstash.com/sitemap.xml`
- **THEN** `/robots.txt` references `Sitemap: https://stackerstash.com/sitemap.xml`, does not disallow `/docs`, and `/sitemap.xml` contains valid XML `<urlset>` entries for `/`, `/features`, `/pricing`, `/security`, `/privacy`, `/terms`, and `/docs`

#### Scenario: Search engine crawler discovers specifications in sitemap
- **WHEN** a crawler requests `/sitemap.xml`
- **THEN** the sitemap contains a valid `<loc>https://stackerstash.com/specifications</loc>` entry

#### Scenario: Search engine crawler discovers help articles
- **WHEN** a crawler requests `/sitemap.xml`
- **THEN** the sitemap contains a `<loc>` for `/docs` and a `<loc>` for each help article

### Requirement: Open Graph, Twitter Cards, and 1200x630 social image
The frontend SHALL serve a `1200x630` PNG social share image at `/og-image.png` and include complete Open Graph (`og:type`, `og:site_name`, `og:title`, `og:description`, `og:url`, `og:image`, `og:image:width`, `og:image:height`, `og:image:alt`, `og:locale`) and Twitter/X (`twitter:card` = `summary_large_image`, `twitter:title`, `twitter:description`, `twitter:image`, `twitter:image:alt`) metadata.

#### Scenario: Link shared on Slack, Discord, X, or LinkedIn
- **WHEN** a social crawler parses the HTML of `https://stackerstash.com/` or `https://stackerstash.com/pricing`
- **THEN** it finds `og:image` pointing to `https://stackerstash.com/og-image.png` (`1200`x`630`), `twitter:card` set to `summary_large_image`, and route-accurate title and description tags

### Requirement: User-initiated social sharing and link copy action
Public marketing pages SHALL provide an accessible share button that invokes the Web Share API when supported and falls back to copying the canonical share URL with clear user feedback.

#### Scenario: Visitor shares Stacker Stash on desktop browser without Web Share API
- **WHEN** a visitor activates the Share button on the marketing page without `navigator.share`
- **THEN** the canonical URL is copied via clipboard fallback and the UI confirms the copy action accessibly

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

### Requirement: PWA service-worker exclusion for crawlers and backend routes
The PWA service-worker configuration SHALL exclude `/robots.txt`, `/sitemap.xml`, `/api/`, `/super-admin/`, and `/media/` from navigation fallback interception.

#### Scenario: Crawler or backend path bypasses PWA HTML fallback
- **WHEN** a client or crawler requests `/robots.txt`, `/sitemap.xml`, or `/api/`
- **THEN** the service worker navigation fallback does not intercept the request or substitute `/index.html`

### Requirement: Public collector tools are crawlable
The production build SHALL prerender `/tools/melt`, `/tools/junk-silver`, and `/tools/gsr` with a unique `h1`, description, canonical URL, and social tags. `/robots.txt` SHALL allow those paths. `/sitemap.xml` SHALL list each of them. The service worker SHALL NOT substitute the app shell for those paths in a way that hides the prerendered content from a no-JS crawler.

#### Scenario: Crawler fetches the melt tool without JavaScript
- **WHEN** a crawler requests the built HTML for `/tools/melt`
- **THEN** the HTML contains the melt calculator heading and a canonical URL of `https://stackerstash.com/tools/melt`

#### Scenario: Sitemap lists the three tools
- **WHEN** a crawler requests `/sitemap.xml`
- **THEN** the sitemap contains locations for `/tools/melt`, `/tools/junk-silver`, and `/tools/gsr`

### Requirement: Sign-in provider origins in the document policy
When Google or Apple sign-in is enabled, HTML document responses SHALL allow the script, connect, and frame origins those buttons require (`accounts.google.com`, `apis.google.com`, and `appleid.apple.com`) in `Content-Security-Policy`. Those origins SHALL NOT be added to API responses, whose policy remains `default-src 'none'`. The policy SHALL NOT add `unsafe-inline` to `script-src`. Passkey ceremonies SHALL remain same-origin and SHALL NOT require a third-party script.

#### Scenario: Configured Google button is not blocked by CSP
- **WHEN** Google sign-in is configured and a browser loads `/login`
- **THEN** the document CSP allows the Google sign-in script and connection endpoints used by that button, and an API response does not

#### Scenario: Passkey registration does not widen script-src
- **WHEN** a user registers a passkey
- **THEN** the ceremony uses the same-origin WebAuthn API and the document policy does not grant `script-src 'unsafe-inline'`

### Requirement: Document policy allows Verification Lab microphone and configured media images
HTML documents SHALL send `Permissions-Policy` with `camera=(self)` and `microphone=(self)`. API responses SHALL keep camera and microphone closed. Document `img-src` SHALL add each origin in `MEDIA_IMG_ORIGINS` when that setting is non-empty.

#### Scenario: Production verification page may use the microphone
- **WHEN** a browser loads a signed-in HTML document from the frontend nginx
- **THEN** `Permissions-Policy` includes `microphone=(self)` and `camera=(self)`

#### Scenario: API responses do not grant microphone
- **WHEN** a client calls any `/api/` route
- **THEN** the response `Permissions-Policy` is `camera=(), microphone=(), geolocation=()`

#### Scenario: Object-storage redirect is an allowed image origin
- **WHEN** `MEDIA_IMG_ORIGINS` is `https://media.example.test` and the browser follows a signed media redirect to that origin
- **THEN** the document CSP `img-src` includes that origin
