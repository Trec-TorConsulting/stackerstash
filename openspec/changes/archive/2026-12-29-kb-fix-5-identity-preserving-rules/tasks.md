# Tasks

## 1. Composition

- [x] 1.1 Add a whole-term denomination parser and use it in `constants.py`, `weight_and_metal.py` and `spot_checks.py`, and verify half cent, half dime and gold eagle tests.
- [x] 1.2 Scope overrides by country, denomination and era, correct the Canadian and Mexican rules, and verify the regression tests.
- [x] 1.3 Exempt precious collector issues in `us_circulating.py` and `weight_and_metal.py` and verify 2026 proof and existing clad guardrail tests.

## 2. Attribution and grading

- [x] 2.1 Scope FS rules and add modern periods to `SERIES_YEAR_RANGES` in `value_drivers.py` and verify with tests.
- [x] 2.2 Fix modifier parsing and eligibility matching on server and both clients and verify shared cases pass.

## 3. Bullion and profiles

- [x] 3.1 Fix parsing in `refiners.py` and `parse_stamped_purity` and verify fraction, fineness, grain and accreditation tests.
- [x] 3.2 Remove the gold default in `fractional_metal.py`, scope `_SINGLE_MINT_TO_NAME` by country, and verify with tests.
- [x] 3.3 Select profiles by metal, size and era in `authentication.py`, unify the alert key, and verify propagation tests.

## 4. Repair and release

- [x] 4.1 Add the item repair command and verify dry-run, lock and rollback tests.
- [x] 4.2 Run `scripts/security_and_coverage.sh` and verify it passes.
