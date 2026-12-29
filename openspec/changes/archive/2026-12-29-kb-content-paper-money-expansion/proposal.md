# Proposal: Banknote security, grading, US types and world notes

## Why

Security features are a single phrase, banknotes reuse the coin grading scale, many US note types and all national bank charters are missing, and world notes are country summaries.

## What Changes

- Add security features per denomination and design.
- Add a dedicated banknote grading scale.
- Add large-size and other US types, national bank charters and known duplicate serials.
- Add per-note world records with serial rules and legal tender status.
- Add scoped coverage of other historical paper.

## Capabilities

### New Capabilities

- `paper-money-expansion`: Extended banknote identification, grading and world coverage

### Modified Capabilities

None.

## Impact

- `data/corpus/`, `catalog/reference_data/grading.py`, `banknote_guru.py`, `catalog/reference_models.py`, banknote panels on both clients.

## Dependencies

- Requires `kb-content-paper-money-core`.
