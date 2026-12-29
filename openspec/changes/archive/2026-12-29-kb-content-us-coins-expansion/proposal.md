# Proposal: US coins: programs, commemoratives, sets and specialist areas

## Why

Multi-design programs are stored one row per year, most commemoratives are missing, annual sets and privy marks are not tied to issues, and colonial, territorial and other specialist coinage is absent.

## What Changes

- Add each design in modern multi-design programs.
- Add every classic commemorative issue and each modern commemorative program.
- Add annual mint and proof set contents and issue-linked privy marks.
- Add scoped coverage of colonial, territorial, pattern, Hawaiian, US-Philippine, token and medal material.

## Capabilities

### New Capabilities

- `us-coinage-programs`: Multi-design programs, commemoratives, sets and related American coinage

### Modified Capabilities

None.

## Impact

- `data/corpus/`, `catalog/reference_data/value_drivers.py` (`PRIVY_MARK_CATALOG`), `catalog/collection_completeness.py`, `catalog/taxonomy.py`.

## Dependencies

- Requires `kb-content-us-coins-core`.
