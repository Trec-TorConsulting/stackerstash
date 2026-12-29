# Tasks

## 1. Provider

- [x] 1.1 Implement the TCGdex client with caching, timeouts and variant-aware pricing in `providers.py` and verify with recorded-response tests.
- [x] 1.2 Switch `valuation/services.py` to the new provider and verify appraisal tests.

## 2. Catalog

- [x] 2.1 Build and review the set crosswalk and verify every legacy set in use is mapped or flagged.
- [x] 2.2 Move set and checklist sync in `reference_sync.py` to TCGdex and verify tests for in-place updates and unmapped records.
- [x] 2.3 Update the source named in `compile_tcg_packs.py` and verify the manifest.

## 3. Credentials and clients

- [x] 3.1 Add the migration removing stored keys, reject new ones, and verify API tests.
- [x] 3.2 Update web and mobile settings and card links and verify with component tests.
- [x] 3.3 Update `docs/USER_GUIDE.md` and verify no active pokemontcg.io reference remains in code or docs.

## 4. Cutover

- [x] 4.1 Compare old and new results for a sample of at least 50 cards and verify discrepancies are resolved.
- [x] 4.2 Run `scripts/security_and_coverage.sh` and verify it passes.
