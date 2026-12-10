# Design

## Context

See proposal.md for why. The public site header is Features, Specifications, Pricing, and Security. Signed-in navigation is the sections in `Layout`: Collection, Sets, Market, Grading, Tax & Estate, Dealer, and Account. `/docs` is not a route. `PRERENDER_ROUTES` and `sitemap.xml` list the marketing pages only. `docs/USER_GUIDE.md` stays in git and is not served by the app.

Screenshots must come from a demo workspace on `https://stackerstash.com`. There is no demo account in the repo.

## Goals / Non-Goals

**Goals:**

- One article renderer used logged out (public header and footer) and signed in (app shell).
- Search that filters the article list in the browser.
- A fixed catalog of articles that matches the current app, each with a real screenshot and alt text.
- Prerendered HTML for `/docs` and every article path.

**Non-Goals:**

- A CMS, Algolia, or a separate docs domain.
- Rewriting `docs/USER_GUIDE.md` into the site source.
- Publishing homelab hostnames, node names, registry addresses, or home-directory Helm paths.
- Changing product behavior outside help, nav, and SEO.

## Decisions

### Articles live in the frontend as content modules

Each article is a small module (title, summary, group, headings, steps, screenshot path, alt text) imported by the docs pages. The site renders those modules. Search reads the same list.

Alternative: render the GitHub user guide. Rejected. That file is one long developer page and is the wrong voice and the wrong information architecture.

Alternative: a hosted docs product. Rejected. It adds an account, a vendor, and a second place to deploy.

### Search is a local text filter

The docs home has a labeled search box. Typing filters articles whose title, summary, or heading contains the query, case-insensitive. No match shows a short empty state and leaves the visitor on `/docs`.

Alternative: server search. Rejected. The corpus is a few dozen static articles.

### Same URLs in both route trees

`/docs` and `/docs/:slug` are registered for logged-out visitors and for signed-in users. Logged-out pages use the public header and footer. Signed-in pages use the app shell and add a Help link to `/docs`. Unknown slugs show a not-found state with a link back to `/docs`, not a redirect to the dashboard.

The public header, the mobile nav drawer, and the site footer include Docs. The signed-in shell includes Help.

### Screenshot capture is a blocked apply step

During implementation, capture screenshots from a demo workspace on production after seeding it with fake items. If that account is not available, stop and ask. Do not screenshot a personal vault, a settings screen with a visible key, or a billing page with a real card. Crop or retake until secrets are gone.

iPhone scan articles use the installed app signed into that same demo workspace. Web articles use desktop screenshots of production. One mobile-width web screenshot is enough to prove the docs page itself wraps; product shots are desktop plus the iPhone scan shots.

Store images under the frontend public help path so prerendered pages can load them without a build-only import graph. Alt text states what the screen is, not "screenshot of".

### Operator and developer articles are public-safe rewrites

Self-host and billing-operations articles explain what an operator does in plain language and link to the in-repo runbooks for private detail. The API article points at the existing OpenAPI page and tells the reader not to paste keys into the help center. The GitHub user guide gets a single line at the top pointing to `https://stackerstash.com/docs`.

### Prerender every public article

Add `/docs` and each `/docs/<slug>` to the prerender route list and the sitemap. Robots must allow `/docs`. Article pages set their own title and description. Crawlers receive the article heading and steps in the static HTML.

## Risks / Trade-offs

- [No demo account at apply time] → Stop before substituting a personal vault. The help center does not ship with placeholder or generated images.
- [Screenshots go stale when the UI changes] → Each article names the control it shows. A later UI change updates that article's shot in the same change. This change does not build an automatic screenshot bot.
- [Public operator articles omit cluster detail] → Readers who self-host still use the repo runbooks. The website will not become the secret operations manual.
- [Large prerender set] → A few dozen static HTML files. Acceptable next to the current marketing prerender.

## Migration Plan

Ship with the frontend image. Rollback is the previous frontend image. Articles and images are static, so there is no data migration.

## Open Questions

None. The demo-account check is an apply stop condition, not an open design choice.
