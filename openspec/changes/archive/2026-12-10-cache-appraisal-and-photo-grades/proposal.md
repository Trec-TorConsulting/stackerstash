# Proposal

## Why

`estimate_item_value_with_ai` has no result cache. Re-appraising the same coin, or a duplicate in the same vault, resends the photos and the full appraisal prompt. Identification already caches SHA-256 and dHash hits for seven days in Redis and thirty days in Postgres. Appraisal needs the same pattern without fuzzy-matching a grade onto a different coin.

## What Changes

- Add a workspace-scoped appraisal result cache: Redis hot path plus a Postgres row, keyed by canonical item identity, valuation mode, and the spot prices used.
- A hit within seven days is reused only when every metal spot that affected the quote is still within 1% of the stored spot. Reconciliation still runs live guides and comps; the cache replaces only the AI call.
- Add a workspace-scoped photo-grade cache keyed by the exact SHA-256 of the normalized photo bytes sent for grading. Hamming-distance matches are not grade hits.
- Cached grades last 90 days and store `estimated_grade`, range, rationale, raw condition, and grading upside. Slab grades and `USER` grades are never overwritten from the cache.
- Quota failures, empty parses, and confidence below the identification cache floor are not stored.
- Photo bytes, item ids, and AI text never cross vaults.

Assumption: the two-phase gate in `defer-ai-until-detail-covered` decides whether a cached payload is sufficient. This change only stores and returns it. Applying this change alone lets `appraise_item` substitute a cache hit for the AI HTTP call while still running the other providers.

## Capabilities

### New Capabilities

- `appraisal-result-cache`: Workspace-scoped reuse of AI appraisal payloads and exact-photo raw grades.

### Modified Capabilities

- `raw-item-grade-estimation`: Reuse an exact photo-grade hit instead of inspecting the same bytes again.
- `multi-source-appraisal-engine`: A cached AI payload is one source in the audit trail, not a short-circuit of guides or comps.

## Impact

- New model and migration beside the existing vision caches. Redis keys follow the `vision:` prefix style and include `workspace.id`.
- `appraise_item` and `estimate_item_value_with_ai`. No public API shape change beyond the existing audit payload noting `CACHE_HIT`.
