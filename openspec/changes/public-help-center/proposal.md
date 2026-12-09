# Proposal

## Why

Collectors cannot find help from the homepage. The only how-to is a long GitHub markdown file that starts at localhost, uses internal wording, and skips most of the product. People need a searchable help center on stackerstash.com, written in plain language, with real screenshots.

## What Changes

- Add a public help center at `/docs`, linked from the marketing header and footer, and reachable after sign-in from the app shell.
- Publish short task articles for every signed-in area: collection, sets, market, grading, tax and estate, dealer tools, account, the mobile app, and operator/developer setup that is safe to publish.
- Each article includes at least one screenshot taken from a production demo vault on stackerstash.com. Personal collections, API keys, and homelab hostnames are never shown.
- Add on-page search of article titles, summaries, and headings. No third-party docs host.
- Keep `docs/USER_GUIDE.md`, `README.md`, and `mobile/README.md` as the developer copies. The website is the customer-facing guide. The GitHub user guide gains a pointer to `https://stackerstash.com/docs` and is not rewritten into the site source.
- Prerender `/docs` and each article so search engines and link previews see the text without JavaScript.

## Capabilities

### New Capabilities

- `help-center`: Searchable public and signed-in help articles, topic groups, screenshots, and plain-language how-tos for the product.

### Modified Capabilities

- `public-marketing-website`: Header, footer, and mobile nav gain a Docs link to `/docs`.
- `user-documentation`: Customer how-tos live on the website. The repository user guide remains the developer copy and points at `/docs`.
- `seo-social-and-edge-delivery`: `/docs` and article routes are public, indexed, prerendered, and listed in the sitemap.

## Impact

- Frontend routes, public header, site footer, signed-in shell, prerender list, sitemap, and robots allow-list.
- New help article content and screenshot assets under the frontend. Screenshots are captured during implementation from a demo workspace on production, not from a personal vault.
- No API or billing behavior change. Operator articles must not publish cluster-internal hostnames, node names, registry addresses, or home-directory chart paths.
