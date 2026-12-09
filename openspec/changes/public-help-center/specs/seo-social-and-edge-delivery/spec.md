# Spec Delta

## MODIFIED Requirements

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
