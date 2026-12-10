# Tasks

## 1. Cert tier

- [x] 1.1 After barcode, OCR, and a static-catalog miss, call the existing cert lookup before the text-only model and Vision AI. Return `CERT_LOOKUP` when the response has a grade plus a title, year, denomination, or catalog number, and do not call a model. Verify an identify test with a mocked PCGS body that no vision client is called and the candidate grade matches the fixture.
- [x] 1.2 Keep a verification-URL-only result on the candidate and continue the cascade. Do not scrape services without an API, and skip the live HTTP call when fewer than 10 seconds remain. Verify tests for an NGC cert with no token, a URL-only payload, and a deadline under 10 seconds.
- [x] 1.3 Run the existing local authenticity check on the `CERT_LOOKUP` success path. Verify the identify response still includes authenticity status.

## 2. Collector-facing note

- [x] 2.1 Update the local-first scan paragraph in `docs/USER_GUIDE.md` so a readable cert can resolve from the grading service before Vision AI. Verify the guide contains that sentence and does not claim every slab photo is sent to a vision model.

## Workflow follow-up

- Shared identity across vaults is `share-public-cert-facts`. This change writes the existing per-vault cert cache only.
