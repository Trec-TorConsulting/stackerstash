# Tasks

## 1. Cache storage

- [x] 1.1 Add workspace-scoped appraisal and photo-grade tables, Redis keys that include the workspace id, a seven-day market TTL, and a ninety-day grade TTL. Verify a migration test that the tables exist and a cross-workspace lookup returns nothing.
- [x] 1.2 Key the market row by canonical identity and valuation mode, and hit only when every stored metal spot is within 1% of the current spot. Key the grade row by the SHA-256 of the normalized photo bytes, with no Hamming match. Verify tests for a spot move over 1%, a spot move under 1%, an exact byte hit, and a near-duplicate byte miss.

## 2. Appraisal integration

- [x] 2.1 On a market hit, pass the cached AI payload into reconciliation, set the audit status to `CACHE_HIT`, and still call configured guides and comps. Do not write a row on HTTP 429, an empty parse, or confidence below 0.70. Verify an appraisal test that Greysheet still runs on a cache hit and a 429 leaves no row.
- [x] 2.2 Do not overwrite a certified grade or a `USER` estimated grade from the photo-grade cache. Verify a test that a user-locked grade remains after a cache hit for the same bytes.

## Workflow follow-up

- The two-phase gate in `defer-ai-until-detail-covered` consumes these hits. This change alone still replaces the AI HTTP call on hit while the other providers run.
