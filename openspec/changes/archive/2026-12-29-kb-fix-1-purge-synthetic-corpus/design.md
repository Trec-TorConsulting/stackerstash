# Design: Purge synthetic corpus data

## Context

`scripts/expand_domain_10_corpus.py` computes mintage from a hash of year, mint and series and tags the output `US_MINT_PD_DOMAIN10`. Other generated batches use `*_D10` tags, `us_star_run_*_r1` and `us_star_frn_*` keys. `scripts/expand_corpus_uplifts.py` mixes hand-listed rows with generated star runs, bar matrices and ratio survival. `scripts/compile_tcg_packs.py` hardcodes its cards. `reference_sync.py` only upserts, and `_sync_coin_master_catalog_to_specs` fills empty pack mintages. `enrich_item_from_new_corpus_fields` marks writes with `CORPUS` provenance.

## Goals / Non-Goals

**Goals:**

- Identify generated rows mechanically from the generator code before deleting that code.
- Make the item repair safe to run in production.

**Non-Goals:**

- Re-verifying every retained hand-entered row (`kb-fix-2-checklist-coverage-and-citations`).
- Acoustic profiles (`kb-fix-3-suspend-unsourced-authenticity-scoring`).
- Rebuilding coverage (`kb-content-*`).

## Decisions

### 1. Ledger before deletion

Run a one-off extraction against the generators to write `data/corpus/retractions/` with former keys, natural keys and values. Matching on source tags alone misses uplift rows and the 44 hand-listed commemoratives that share the `US_MINT_PD_DOMAIN10` tag, which are kept with survival cleared.

### 2. Delete the generators

Remove both expansion scripts and strip hardcoded cards from `compile_tcg_packs.py` so it compiles only from checked-in input files. Disabling them behind a flag would leave a path back in.

### 3. Corrections as data

Start from `audit-findings.md` in this change. Store confirmed errors in `data/corpus/known_errors.csv` (record, field, wrong value, correct value, citation). The compiler rejects wrong values. Uncertain corrections are left empty.

### 4. Prune by ownership

Delete only rows whose `source_name` or key prefix marks corpus ownership. For pack rows, recompute mintage and survival from source instead of fill-if-empty. Truncating whole tables would drop live feed rows.

### 5. Repair by value match

A field is repaired only when provenance is corpus-derived and the value equals a ledger value for that natural key. Clearing all corpus-sourced fields would discard good data.

## Risks / Trade-offs

- **Good rows removed with a batch** → Review a sample of each batch and keep hand-listed rows that pass review.
- **Tests depend on generated fixtures** → Move those tests to retained records or test-local fixtures.
- **Values copied without provenance** → Report them in the dry run for manual review and do not change them.
- **Overlay lookup assumes a fallback** → Clients hide the overlay when none matches.

## Migration Plan

1. Extract the ledger, then purge sources and rebuild with a new `bundle_version`.
2. Deploy, run `seed_static_reference`, and flush identification and appraisal AI caches.
3. Run the repair in dry-run mode, review counts, then apply.
4. Rollback: reverse the repair run from its log and redeploy the prior image. The prior corpus remains in git history.
