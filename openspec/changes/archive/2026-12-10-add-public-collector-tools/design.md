# Design

## Context

See proposal.md. `MeltCalculatorCard` already computes melt on `/specifications`. Constitutional factors live in `CONSTITUTIONAL_SILVER_FACTORS` (`US_90_CIRC` is `0.715` fine ounces per dollar of face). The marketing newsletter control is `NEWSLETTER_MAILTO`. Help articles already require demo-vault screenshots. Public routes are prerendered from `frontend/src/prerender.tsx`.

## Goals / Non-Goals

**Goals:**

- Anonymous melt, junk-silver, and GSR pages that share the app's math.
- Double opt-in newsletter storage.
- A real screenshot on each marketing capability tab.

**Non-Goals:**

- Saving a tool result into a vault without registration.
- A second calculator implementation with different copper conversion.
- Replacing the help center.

## Decisions

1. **Public spot read is a new unauthenticated route.** `GET /api/v1/public/spots` returns the latest `SpotPriceSnapshot` metals only, with cache headers of 60 seconds and the existing auth rate-limit helper keyed by IP. It does not reuse the portfolio summary endpoint.
2. **Tool pages call the shared helpers.** Melt uses `MeltCalculatorCard` with the public quotes. Junk silver calls `GET /api/v1/public/junk-silver?preset=&face=` which uses `constitutional_fine_oz`, so the page cannot drift from the dealer calculator. GSR is gold divided by silver on the client from the public quotes, with a missing-quote empty state.
3. **Newsletter table.** `NewsletterSubscriber` email (unique, stored lowercased), status `pending|subscribed|unsubscribed`, `confirm_token_hash`, `unsubscribe_token_hash`, timestamps. Confirmation and unsubscribe are `GET` pages `/newsletter/confirm?token=` and `/newsletter/unsubscribe?token=` so the email link works without the SPA knowing the hash. Tokens are single-use for confirm. The API response text is always "Check your email if this address can subscribe."
4. **Screenshots reuse the help-center rule.** Each showcase tab gets an image under `frontend/public/marketing/`. Apply may reuse an existing `/help/*.png` when that shot actually shows the tab's workflow, and otherwise captures a new one from the demo vault. No personal vault, no keys, no cluster hostnames. Alt text is the tab's action, not "screenshot".

## Risks / Trade-offs

- [Public spots endpoint is a small scrape target] → IP rate limit and 60-second cache. No historical series on this route.
- [Confirm links in spam] → One email per address per hour. Resend failure returns 503 and does not mark the row subscribed.
- [Prerender cannot call the live API at build time] → Prerender shows the form and a note that the estimate loads from the live quote. The crawler scenario requires the heading and canonical URL, not a baked price.

## Migration Plan

New table and new static routes. The mailto control is removed in the same frontend release as the form. Rollback restores the mailto link and leaves the table unused.

## Open Questions

None.
