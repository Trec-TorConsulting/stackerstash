# Tasks

## 1. Production data

- [x] 1.1 Build the report importer and backfill available months, reconciling totals to verify.
- [x] 1.2 Load the series, signature and prefix table from 1928 onward and verify it against the official prefix list.
- [x] 1.3 Register the monthly refresh feed and verify with a sample report.

## 2. Analysis

- [x] 2.1 Implement scoped analysis and consistency checks, update all callers, and verify tests.
- [x] 2.2 Unify serial parsing on all platforms and verify shared cases.
- [x] 2.3 Fix issuer and pricing scope in `reference_catalog.py` and `local_pricing.py` and verify tests.

## 3. Condition and metal notes

- [x] 3.1 Author error and defect diagnostics and support recording them and verify save tests.
- [x] 3.2 Load Goldback and Silverback issues, drive all parsers and pickers from the registry, and verify tests on each platform.
