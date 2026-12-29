# Proposal: Mint errors, major varieties, damage and designations

## Why

Mint errors exist as about 20 one-line classes, only 4 percent of varieties link to a parent issue, there are four damage rules, and designation eligibility ignores the grading service, year and grade.

## What Changes

- Add a hierarchical mint error taxonomy with severity measures and lookalikes.
- Publish a verified, deduplicated set of major varieties linked to issues.
- Add diagnostics for damage and details grades and rework the triage flow.
- Define designation eligibility per grading service.

## Capabilities

### New Capabilities

- `coin-variety-and-condition-reference`: Mint errors, varieties, damage and grading designations

### Modified Capabilities

- `variety-error-triage`: Reclassify machine doubling

## Impact

- `data/corpus/varieties_and_errors.csv`, `pmd_rules.csv`, `pmd_triage_tree.json`, `designation_eligibility.json`, `catalog/attribution.py`, `catalog/spot_checks.py`, `catalog/reference_data/grading.py`, triage wizards on both clients.

## Dependencies

- Requires `kb-fix-4-strict-reference-matching`, `kb-fix-5-identity-preserving-rules` and `kb-foundation-2-single-source-corpus`. Variety links need the issues from `kb-content-us-coins-core`.
