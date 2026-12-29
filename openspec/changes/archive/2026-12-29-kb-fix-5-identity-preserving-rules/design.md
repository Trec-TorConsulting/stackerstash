# Design: Fix rules that corrupt metal or identity

## Context

`detect_transition_year_metal` tests `"quarter" in d_norm` and `"half" in d_norm`. The `_POST_1964_CLAD_DENOM_RE` branch has no country test. `ERROR_AND_VARIETY_CATALOG` keys on bare FS codes. `fractional_metal.py` uses `inferred_metal or "GOLD"`. `reference_catalog.py` and `spot_checks.py` read `is_high_risk_counterfeit` while `get_authentication_profile` emits `has_counterfeit_alert`.

## Goals / Non-Goals

**Goals:**

- Contain each faulty rule with the smallest scoped change and a regression test.

**Non-Goals:**

- Moving these rules into corpus tables (`kb-foundation-1-canonical-corpus`) and full designation rules (`kb-content-varieties-errors-core`).

## Decisions

### 1. Denomination parser first

One parser returns a canonical denomination, longest phrase first. Adding exclusions to each rule would leave gaps.

### 2. Abstain when unsure

Rules return no change for unknown country or ambiguous finish.

### 3. Emit both alert keys briefly

Emit the canonical key and keep the old one for one release so installed clients keep working.

## Risks / Trade-offs

- **Narrower overrides let some bad AI metal values through** → Keep the existing clad guardrail tests for US circulating coins.
- **Original values were overwritten** → Recompute from the reference match and report items that cannot be resolved.

## Migration Plan

1. Deploy the fixes, then run the repair in dry-run and apply modes. Rollback reverts the code and the repair run.
