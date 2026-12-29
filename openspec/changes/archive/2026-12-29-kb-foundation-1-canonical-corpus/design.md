# Design: Canonical issue model, provenance and validation

## Context

`coin_master_catalog.csv` has `spec_id` but never fills it. `world_ancient_taxonomy.csv` mixes issuer, ruler and several denominations in free text. `StaticNumismaticSpec.purity` defaults to 0.999 and `StaticBanknoteSpec.size_class` to `SMALL`. `_validate_corpus` checks keys, regexes and unit math only.

## Goals / Non-Goals

**Goals:**

- A model that all six content domains can load into without further redesign.

**Non-Goals:**

- Migrating every parallel store (`kb-foundation-2-single-source-corpus`).
- Loading new content.

## Decisions

### 1. Opaque identifiers

Use prefixed ULIDs stored in the source files. Natural-key identifiers would change when a fact is corrected.

### 2. CSV stays the authoring format

Add `sources.csv`, `issuers.csv`, `mints.csv`, `types.csv`, `specs.csv`, `issues.csv`, `estimates.csv`, `aliases.csv` and `field_sources.csv`. This keeps the stdlib compiler and readable diffs.

### 3. Normalized tables beside existing ones

Add canonical tables and project them into the current `Static*Spec` tables during transition, so matchers keep working.

### 4. Nullable purity

Make purity nullable and update readers. A sentinel value would repeat the original problem.

### 5. Validation in the compiler

Keep checks in `_validate_corpus` and collect all errors.

## Risks / Trade-offs

- **Wide impact of nullable purity** → Audit readers and add tests before migrating.
- **Projection drift** → Generate projections only from canonical tables and test parity.

## Migration Plan

1. Add schema and empty tables, then convert one series end to end.
2. Convert remaining retained records and write aliases.
3. Backfill item links. Rollback drops the new tables and columns while legacy keys remain.
