# Tasks

## 1. Identify and withdraw generated data

- [x] 1.1 Extract generated keys and values from both expansion scripts and `compile_tcg_packs.py` into `data/corpus/retractions/` and verify the ledger counts per dataset against the audit figures.
- [x] 1.2 Remove generated rows from `coin_master_catalog.csv`, `varieties_and_errors.csv`, `world_ancient_taxonomy.csv`, `bullion_refiners.csv`, `banknote_rules.csv`, `cards_ocr.csv` and `us_star_runs.json`, and verify with a test that no ledger key remains.
- [x] 1.3 Remove generated overlays from `die_marker_overlays.json` and both client copies, hide the overlay when none matches, and verify with web and mobile tests.
- [x] 1.4 Replace hardcoded cards in `compile_tcg_packs.py` with checked-in input files, omit empty packs, and verify the pack manifest test passes.
- [x] 1.5 Delete both expansion scripts and verify no Makefile, CI or test reference remains.

## 2. Clear estimates and known errors

- [x] 2.1 Clear ratio survival and threshold tiers in `coin_master_catalog.csv` and verify with tests that curated key dates survive.
- [x] 2.2 Record the errors from `audit-findings.md` in `data/corpus/known_errors.csv`, apply corrections to CSVs, packs and `reference_data/`, and verify a compiler test rejects a reintroduced wrong value.
- [x] 2.3 Remove borrowed presets from `_generate_guru_extension.py` output and verify the Canadian dime and UK shilling regression tests.
- [x] 2.4 Rebuild the corpus with a new `bundle_version` and verify `make compile-corpus` and CI drift checks pass.

## 3. Prune serving stores

- [x] 3.1 Add ownership-scoped pruning and recomputation to `reference_sync.py` and verify tests cover removal, cleared copies and untouched live rows.
- [x] 3.2 Invalidate match, identification and appraisal caches on a new bundle version and verify with a stale-cache test.
- [x] 3.3 Rebuild derived card checklists in `collection_completeness.py` and verify a test shows retracted entries are gone.

## 4. Repair user items

- [x] 4.1 Add a repair log model and the `repair_retracted_corpus_fields` command with dry-run and rollback, and verify tests cover clearing, replacement, `USER` fields, locked items and idempotence.
- [x] 4.2 Document the repair procedure in `docs/OPERATIONS_RUNBOOK.md` and verify the documented commands run locally.

## 5. Release check

- [x] 5.1 Update tests that relied on generated fixtures and verify `scripts/security_and_coverage.sh` passes together with `kb-fix-2-checklist-coverage-and-citations`.
