# Proposal: Knowledge browser, corrections and upkeep

## Why

Users cannot search the knowledge base or report an error in it, new mintages and releases arrive only through ad hoc edits, and AI-learned checklists can enter static data unreviewed. The glossary holds 15 terms and there is no care guidance.

## What Changes

- Add search and browse for issues, varieties, errors and guides on web and mobile.
- Add an error reporting flow with operator review.
- Add scheduled intake of new data into a review queue, and route learned checklists through the same review.
- Expand the glossary and add handling, storage and conservation guides.

## Capabilities

### New Capabilities

- `knowledge-base-browser`: Searching and reading the knowledge base
- `corpus-stewardship`: Corrections, scheduled intake and review

### Modified Capabilities

- `static-reference-completeness`: Require review before learned data becomes static

## Impact

- New reference API endpoints and models, `catalog/collection_learning.py`, `catalog/reference_data/grading.py`, Celery schedules, a new web route, `AdminPortalPage.tsx`, mobile screens, `data/corpus/`.

## Dependencies

- Requires `kb-foundation-1-canonical-corpus` and `kb-foundation-2-single-source-corpus`. Offline browsing uses `kb-foundation-5-offline-corpus-delivery`.
