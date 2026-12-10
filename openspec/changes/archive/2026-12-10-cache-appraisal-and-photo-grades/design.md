# Design

## Context

See proposal.md. Identification stores `ImageIdentificationCache` and `CertLookupCache` per workspace, with Redis for seven days and Postgres for thirty. Appraisal has no equivalent. Fuzzy dHash is already forbidden for paper and slabs because near-matches swap serials. Grades are at least that sensitive.

## Goals / Non-Goals

**Goals:**

- Reuse a successful AI payload and an exact-photo grade inside one vault.
- Leave guides, comps, and melt on the live path.

**Non-Goals:**

- The decision that a cached payload is enough to skip other gaps (`defer-ai-until-detail-covered`).
- Sharing AI text across vaults.
- Fuzzy image identity.

## Decisions

1. **Two tables.** `AppraisalAiCache` holds the normalized AI dict, canonical key, valuation mode, spot map, and `expires_at` of seven days. `PhotoGradeCache` holds grade fields and the SHA-256 of the normalized JPEG/PNG bytes actually prepared for the provider, with `expires_at` of ninety days. Alternative: one JSON blob on `CollectionItem`. Rejected because a second copy of the same photos in the vault would miss.
2. **Canonical key.** Category, year, mint mark, denomination, series, variety, metal, weight, purity, grading service, grade or estimated grade, and cert number. Hash that tuple with the workspace id and valuation mode. Do not include title, so a rule-title rewrite still hits.
3. **Spot guard.** Store the spot decimals used for metals on the item. Hit only when each stored metal is within 1% of `get_latest_spot_map()`. Compare with `Decimal`, not float.
4. **Exact photo hash.** Hash the bytes after the existing orientation and downscale step (`limit=2`, max dimension 768). Hamming distance is never a grade hit. Paper and slabs use the same exact rule.
5. **Write rules.** Write only after a normalized payload with a positive mid value, or a grade triple (grade, range, rationale). Do not write on HTTP 429, empty JSON, or `ai_confidence` below 0.70 when that field is present.
6. **Read path.** `appraise_item` looks up both keys before `_run_ai`. A market hit supplies the AI tuple and sets `ai_status=CACHE_HIT`. A grade hit is passed in so a later text-only call cannot overwrite it. Other providers stay in the pool.
7. **Redis.** Keys `vision:appraisal:{workspace_id}:{digest}` and `vision:photograde:{workspace_id}:{sha256}`, TTL matching the row. Postgres is the source of truth after Redis eviction. Redis errors are logged and skipped, matching `vision/cache.py`.

## Risks / Trade-offs

- [Canonical key collides two different varieties] → Variety and cert number are part of the key. A missing variety does not share a row with a named variety.
- [Downscale settings change and every grade misses] → Acceptable. Old rows expire. Do not fuzzy-match across encodings.
- [Stale AI quote outranks a new Greysheet price] → Reconciliation order is unchanged. The cache is only the AI input.

## Migration Plan

Add the tables in one migration. Empty cache behaves as today. Rollback drops the tables. No backfill of old `ValuationHistory` rows.

## Open Questions

None.
