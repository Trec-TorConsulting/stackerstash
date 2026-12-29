# Proposal: Sovereign bullion, physical properties and counterfeits

## Why

Bullion records mix eras and sizes, four density tables disagree, tolerances are flat defaults, and counterfeit diagnostics omit several heavily faked series.

## What Changes

- Record sovereign bullion by program, metal, size and era with dated security features.
- Add missing programs and larger sizes.
- Replace the density tables with one sourced physical properties table and per-issue tolerances.
- Expand counterfeit diagnostics.

## Capabilities

### New Capabilities

- `bullion-reference`: Sovereign bullion specifications and physical authentication data

### Modified Capabilities

None.

## Impact

- `data/corpus/`, `catalog/reference_data/constants.py`, `authentication.py`, `catalog/hydration.py`, `catalog/fractional_metal.py`, `verification/evaluator.py`, client verification code.

## Dependencies

- Requires `kb-fix-3-suspend-unsourced-authenticity-scoring`, `kb-fix-5-identity-preserving-rules` and `kb-foundation-2-single-source-corpus`.
