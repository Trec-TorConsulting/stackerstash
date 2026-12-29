# Tasks

## 1. Retrieval

- [x] 1.1 Build the candidate retriever and indexes and verify recall on a labeled query set and the latency budget.

## 2. Identification

- [x] 2.1 Add the observation and selection schema and validator and verify tests for invalid and contradictory selections.
- [x] 2.2 Wire retrieval, selection and second-pass resolution into `identify_images` and `_attempt_ocr_fallback` for every provider and verify provider tests.
- [x] 2.3 Remove embedded catalog facts from prompts and verify the CI prompt audit.
- [x] 2.4 Add candidate choice and the not-in-catalog marker to web and mobile scan review and verify with component tests.

## 3. Appraisal

- [x] 3.1 Remove AI spec inference from `ai_gate.py` and `valuation/services.py` and verify gate and merge tests.
- [x] 3.2 Invalidate cached identifications from the old pipeline on switchover and verify with a test.

## 4. Telemetry

- [x] 4.1 Add telemetry events, retention and rollups and verify tests that excluded data is never stored.
- [x] 4.2 Add the operator backlog report and verify the API test and access control.

## 5. Rollout

- [x] 5.1 Assemble a labeled evaluation set and script, document it in `docs/OPERATIONS_RUNBOOK.md`, and verify the comparison report is produced.
- [x] 5.2 Run `scripts/security_and_coverage.sh` and verify it passes.
