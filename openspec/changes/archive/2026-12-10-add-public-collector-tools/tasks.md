# Tasks

## 1. Public quotes and newsletter API

- [x] 1.1 Add `GET /api/v1/public/spots` and `GET /api/v1/public/junk-silver` using `constitutional_fine_oz`, with IP rate limits and no vault fields. Verify an API test that `US_90_CIRC` and face `10` returns `7.15` fine ounces and that the spots payload has no workspace id.
- [x] 1.2 Add `NewsletterSubscriber` and the public subscribe, confirm, and unsubscribe routes with generic responses and Resend confirmation when configured. Verify API tests for pending-until-confirm, identical response on a duplicate email, unsubscribe, and HTTP 503 when `RESEND_API_KEY` is empty.

## 2. Public pages and SEO

- [x] 2.1 Add `/tools/melt`, `/tools/junk-silver`, and `/tools/gsr`, prerender them, and list them in robots and the sitemap. Verify the SEO test that each built HTML file has its `h1` and canonical URL and that the sitemap contains all three paths.
- [x] 2.2 Replace the marketing mailto newsletter control with the confirm form, and add one demo-vault screenshot with alt text to each capability showcase tab. Verify the marketing test that the newsletter control is a form and that each tab exposes an image whose alt text is non-empty.

## 3. Docs

- [x] 3.1 Add a short USER_GUIDE note that the public calculators are estimates and do not write into a vault. Verify the guide links to `/tools/melt` and does not describe the newsletter as a mailto link.

## 4. Browser pass for this change

- [x] 4.1 Open `/tools/melt`, `/tools/junk-silver`, and `/tools/gsr` signed out, run a silver melt and a `$10` circulated junk calculation, and submit the newsletter form (confirm the pending response; do not need a live inbox if Resend is unset and the UI shows the unavailable or check-email state correctly). Verify the pages work on a desktop viewport and a narrow mobile viewport.
