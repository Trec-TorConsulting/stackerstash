# Proposal

## Why

Stackers search for melt value, junk-silver face multiples, and the gold/silver ratio before they search for vault software. Those tools already exist in pieces inside specifications and the dashboard, and the public site still asks for newsletter signup by opening a mail client. A public tool and a real signup list are the acquisition surface.

## What Changes

- Publish prerendered public tools at `/tools/melt`, `/tools/junk-silver`, and `/tools/gsr`. They use the same spot math as the app, show a clear "estimate" label, and do not require an account. Each page links to register.
- Add the tool URLs to the sitemap, robots allow-list, and prerender routes, with unique titles and descriptions.
- Replace the marketing `mailto:` newsletter control with a form that stores the address, sends a confirmation through Resend when configured, and only marks the address subscribed after the person confirms. Unsubscribe works without an account.
- Marketing capability showcase tabs include at least one real product screenshot per tab (the same demo-vault rule already used by the help center: no personal collection, no keys, no internal hostnames).

Assumptions: tool spot quotes come from the existing public-or-cached spot endpoint. If that endpoint is authenticated today, this change adds a cacheable public quote read with no portfolio data. Newsletter confirmation is required (double opt-in). The coming-soon page does not grow a second form.

## Capabilities

### New Capabilities

- `public-collector-tools`: Anonymous melt, junk-silver, and gold/silver ratio pages.

### Modified Capabilities

- `public-marketing-website`: Confirmed newsletter signup and real screenshots in the capability showcase.
- `seo-social-and-edge-delivery`: Prerender, robots, and sitemap include the public tool routes.

## Impact

- New frontend routes and prerender entries, `frontend/src/pages/MarketingPage.tsx`, `frontend/src/data/marketingCatalog.ts`.
- Public spot quote and newsletter endpoints, rate limited, no vault data.
- Help center is unchanged except a docs link from the tools. Screenshot files live under `frontend/public/` and must be captured from the demo vault called for by the help-center spec.
