# Design

## Context

See proposal.md for motivation. Models already hold variety/error/Friedberg/Pick/`fancy_serial_tags` and rich numismatic columns; `ItemOut` omits many of them; identify keeps static match identity but drops `specs`; `_merge_enriched_specs` only merges a fixed coin-spec list from PCGS/Numista/AI. Companion change `complete-static-reference-catalog` deepens the corpus; this design wires “have it → store it → show it.”

## Goals / Non-Goals

**Goals:**
- Single hydration helper used by identify→save, create/patch enrichment, appraisal, and backfill
- Full field exposure on API + item detail / scan review
- Strict USER provenance preservation; static > external catalog > AI for empty fields
- Safe backfill for existing vaults

**Non-Goals:**
- Building the mintage/variety corpus itself (companion change)
- Storing commercial price guides
- Auto-picking among ambiguous VAM candidates
- Redesigning valuation math

## Decisions

### 1. Shared `hydrate_item_from_sources` helper
**Choice:** Centralize merge logic (extend `_merge_enriched_specs`) to accept ordered sources: `STATIC` / `TRANSITION`, `PCGS`, `NUMISTA`, paper analyzers, card catalogs, `AI`. Call from appraisal, post-identify save, and backfill.
**Why:** Today scan and appraisal diverge; one helper prevents re-dropping specs.
**Alternatives:** Duplicate merge in vision vs valuation — rejected.

### 2. Add `is_key_date` on `CollectionItem` (boolean)
**Choice:** First-class nullable/bool field + provenance key, rather than only tags or AI tier.
**Why:** Specs require displayable key-date; tags are easy to miss; collectibility_tier is not a boolean fact.
**Alternatives:** `attributes["is_key_date"]` — acceptable fallback if migration churn is a concern; prefer column for query/filter.

### 3. Expose existing variety/paper columns on `ItemIn`/`ItemOut`
**Choice:** Wire `vam_number`, `fs_number`, `breen_number`, `overton_number`, `snow_number`, `error_type`, `friedberg_number`, `pick_number`, `fancy_serial_tags`, `is_key_date` through catalog API and frontend types; keep grading variety PATCH as a convenience alias that sets the same columns.
**Why:** Columns already exist; hiding them blocks the one-stop-shop goal.

### 4. Identify candidate shape
**Choice:** Attach `specs` + `variety_candidates` + `is_key_date` on vision candidate; ScanAdd/review maps them into create payload; server also re-hydrates on create as a safety net.
**Why:** Client visibility + server authority.

### 5. Ambiguous varieties
**Choice:** Persist `variety_candidates` in `attributes` or a well-known JSON key for UI selection; only auto-write attribution fields when a single high-confidence famous-error match exists.
**Why:** Avoid false VAM attribution.

### 6. Backfill
**Choice:** Management command + optional authenticated workspace API job that iterates items, runs static match (and optional BYOK), applies hydrate helper, reports updated counts. Batch/limit for prod safety.
**Why:** Existing inventory otherwise stays sparse forever.

### 7. Mobile parity
**Choice:** Shared API fields; update mobile item detail/scan review in the same change where screens already mirror web specs panels.
**Why:** Native client is a first-class surface per project specs.

## Risks / Trade-offs

- **[Risk] Over-writing good empty-but-intentional blanks** → Mitigation: only fill when source has non-empty value; USER wins; allow clear+USER to stick.
- **[Risk] Ambiguous static matches hydrate wrong mintage** → Mitigation: require same confidence threshold as identify auto-sort; no hydrate on weak matches.
- **[Risk] API schema churn for clients** → Mitigation: additive fields with defaults; no breaking renames.
- **[Risk] Backfill load on large vaults** → Mitigation: chunked jobs, rate limits, dry-run flag.
- **[Risk] Ordering vs corpus change** → Mitigation: hydration works with whatever corpus exists; completeness improves as companion ships.

## Migration Plan

1. Migration for `is_key_date` (if column approach).
2. Ship API schema + hydrate helper + appraisal/identify wiring behind additive responses.
3. Update web/mobile specs panels and scan review.
4. Run optional backfill per workspace after deploy.
5. Rollback: additive fields unused if helper reverted; no destructive data migration.

## Open Questions

- Whether `variety_candidates` live under `attributes["variety_candidates"]` vs a dedicated JSON column—either satisfies specs if documented and returned on `ItemOut`.
