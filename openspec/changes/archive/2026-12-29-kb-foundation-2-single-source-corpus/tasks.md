# Tasks

## 1. Inventory and conversion

- [x] 1.1 Record every parallel fact store in `docs/corpus-inventory.md` and verify each has an owner table.
- [x] 1.2 Convert packs and root fixtures into canonical tables and verify a parity report.

## 2. Sync

- [x] 2.1 Replace the import paths with one transactional loader and verify field-preservation and rollback tests.
- [x] 2.2 Load set templates from corpus definitions in `seed_core_collection_packs` and verify completeness tests.

## 3. Consumers

- [x] 3.1 Merge or wire `us_series`, `modern_bullion`, `metallurgy_specs`, `pmd_rules`, `dealer_rules` and `cards_ocr` as designed and verify a consumer test for each surviving table.
- [x] 3.2 Switch `storage_fit.py`, `constants.py`, `value_drivers.py`, `grading.py`, `cert_patterns.py`, `goldback.py` and `STATIC_REFERENCE_CATALOG` to corpus data and verify parity tests.
- [x] 3.3 Generate client data files from the compiler and verify client tests.

## 4. Guardrails

- [x] 4.1 Derive manifest metadata and add CI checks for drift and orphan tables, and verify both checks fail on a seeded violation.
- [x] 4.2 Update `docs/corpus-postgres-drizzle-schema.md` and verify `scripts/security_and_coverage.sh` passes.
