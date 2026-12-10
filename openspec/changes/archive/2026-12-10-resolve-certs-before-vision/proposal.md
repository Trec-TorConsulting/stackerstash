# Proposal

## Why

Identification already reads a workspace cert cache and then often sends the slab photo to Vision AI. The appraisal path already knows how to call PCGS and PSA (`lookup_cert_metadata`) and how to build an official verification URL. Doing that live lookup before any LLM, when barcode or OCR has a real cert number, identifies the slab with the grading service's own facts and leaves Vision AI for items those facts do not cover.

## What Changes

- After barcode and OCR produce a valid grading service and cert number, and before the text-only LLM or Vision AI, identification calls the same cert lookup appraisal uses.
- If the lookup returns a grade plus at least one of title, year, denomination, or catalog number, identification returns that candidate with `provider_used=CERT_LOOKUP` and does not call a vision or text model.
- A verification URL alone is kept on the candidate and the cascade continues. NGC, PMG, and other services without a configured API do not error and do not get scraped.
- Local authenticity checks still run. The 35-second identify deadline still applies; the live HTTP call is skipped when fewer than 10 seconds remain.
- Cache writes stay on the existing cert cache. This change does not make that cache global.

Assumption: price-guide dollars from PCGS are stored for later appraisal and are not required to skip Vision AI. Identity facts are enough. `share-public-cert-facts` may later let another vault reuse those identity facts; this change works with today's per-vault cache.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `vision-identification`: Insert a live cert lookup tier ahead of text-only LLM and Vision AI.

## Impact

- `identify_images` in `backend/apps/vision/services.py`, reusing `lookup_cert_metadata` in `backend/apps/valuation/providers.py`.
- BYOK PCGS and PSA tokens already on the workspace. No new provider and no new client field beyond `provider_used`.
