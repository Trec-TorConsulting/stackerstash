# Tasks

## 1. Coins and varieties

- [x] 1.1 Implement exact, order-independent coin lookup in `hydration.py` and verify tests for unknown mints, unmarked eras and conflicts.
- [x] 1.2 Fix `_mint_matches` in `spot_checks.py`, mark genuine all-mint rows `ANY`, and verify the 1983-D regression test.
- [x] 1.3 Require an exact match in both `findDieMarkerOverlay` implementations and verify with client tests.

## 2. Cards and banknotes

- [x] 2.1 Implement strict card matching in `hydration.py` and `reference_catalog.py` and verify the name-only, conflict and set-only tests.
- [x] 2.2 Implement exact matching in `lookup_star_note_run`, remove defaults in `hydration.py` and `vision/services.py`, and verify the denomination and suffix tests.
- [x] 2.3 Separate Pick and Friedberg lookup in `reference_catalog.py` and verify the P-122 test.

## 3. Parity

- [x] 3.1 Add shared matching cases, align both offline cascades, and verify the cases pass on all three platforms.
- [x] 3.2 Run `scripts/security_and_coverage.sh` and verify it passes.
