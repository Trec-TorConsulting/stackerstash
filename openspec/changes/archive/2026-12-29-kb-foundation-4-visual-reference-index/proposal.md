# Proposal: Populate the visual reference index

## Why

The visual matching stage is built but ships with no reference embeddings, so it never contributes to identification. A licensed image set per type would let visually distinctive items resolve without AI.

## What Changes

- Maintain a manifest of licensed reference images keyed to canonical types.
- Build, version and publish embedding indexes from that manifest.
- Cover an initial checklist of US coin types, major bullion and US banknote designs.
- Calibrate matching thresholds on held-out photos and report coverage.

## Capabilities

### New Capabilities

- `visual-reference-library`: Licensed reference imagery and the index built from it

### Modified Capabilities

- `vision-identification`: Allow per-category calibrated thresholds

## Impact

- `vision/embeddings.py`, `vision/models.py`, `build_visual_reference_index`, object storage, deployment configuration in the HomeLab chart, `docs/OPERATIONS_RUNBOOK.md`.

## Dependencies

- Requires `kb-foundation-1-canonical-corpus`. Feeds `kb-foundation-3-corpus-grounded-identification`.
