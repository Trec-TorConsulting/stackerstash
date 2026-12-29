# Tasks

## 1. Data and evaluation

- [x] 1.1 Add source fields to acoustic profiles, clear unsourced frequencies and reed counts in every copy, and verify a test finds no unsourced target in compiled output.
- [x] 1.2 Gate ping and reed checks in `evaluator.py`, add the inconclusive outcome, and verify unit tests for each path.
- [x] 1.3 Stop copying unsourced targets in `hydration.py` and `spot_checks.py` and verify with regression tests.

## 2. Clients

- [x] 2.1 Hide unavailable ping targets and tones in the web Verification Lab and verify with component tests.
- [x] 2.2 Apply the same gating in `mobile/src/utils/physicalAuth.ts` and `VerificationLabCard.tsx` and verify with mobile tests.
- [x] 2.3 Update `docs/USER_GUIDE.md` and verify it no longer promises ping verdicts.

## 3. Stored results

- [x] 3.1 Add a re-evaluation command with dry-run and rollback and verify tests for ping-only and mixed logs.
- [x] 3.2 Run `scripts/security_and_coverage.sh` and exercise the Verification Lab in a browser to verify other checks still work.
