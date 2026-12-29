# Tasks

## 1. Facilities and types

- [x] 1.1 Register sources and load mint facilities and verify operating-year tests.
- [x] 1.2 Load types, specification periods and identification fields and verify a completeness report for required fields.

## 2. Issues and mintages

- [x] 2.1 Load 2026 issues and the cent cutoff, replace hardcoded rules in `us_circulating.py`, and verify the 2026 checklist.
- [x] 2.2 Load modern circulating and collector issues from 1965 onward and verify totals against Mint reports.
- [x] 2.3 Load 1900 to 1964 issues and verify yearly totals.
- [x] 2.4 Load 1793 to 1899 issues, including gold by mint, and verify yearly totals.

## 3. Use

- [x] 3.1 Add validity warnings to identification and both clients and verify with tests.
- [x] 3.2 Register the Mint production feed for refresh and verify with a sample file.
- [x] 3.3 Promote the checklists to required and verify `make compile-corpus` passes.
