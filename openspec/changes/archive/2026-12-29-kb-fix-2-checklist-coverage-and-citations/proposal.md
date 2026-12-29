# Proposal: Replace row-count floors with checklists and citations

## Why

Specs, tests and coverage status measure the corpus by minimum row counts, which rewarded generated data. Hand-entered records also carry errors: only 20 of 110 named Magic cards matched Scryfall, and many curated variety codes and recent mintages are wrong. Coverage needs to mean that specific, cited facts are present.

## What Changes

- Define coverage as named checklists of expected records, each with expected values where known.
- Require a citation on every published corpus record and reject labels that misattribute a source.
- Re-verify retained hand-entered records, holding back high-risk classes until each record is checked.
- Report coverage per checklist, including which entries are missing.
- Replace count-based spec requirements and tests.

## Capabilities

### New Capabilities

- `corpus-coverage-assurance`: Checklist-based coverage, citations and review of retained records

### Modified Capabilities

- `static-reference-completeness`: Replace threshold-based coverage and require real citations
- `coin-spotter-guide`: Limit spotter coverage to reviewed rows

## Impact

- `data/corpus/checklists/` (new), `scripts/compile_static_corpus.py`, `catalog/reference_sync.py` (`COVERAGE_THRESHOLDS`, `get_reference_coverage_status`), `/coverage` API.
- Tests: `test_corpus_knowledge_uplifts.py`, `test_phase0_and_domain10_uplifts.py`, `test_complete_static_reference_catalog.py`, `test_expand_static_guru_corpus.py`, `test_spotter_guide_and_corpus.py`.

## Dependencies

- Covers audit fix 2 and the re-verification of hand-entered rows.
- Ships with `kb-fix-1-purge-synthetic-corpus`.
- `kb-foundation-1-canonical-corpus` extends the citation introduced here into full provenance.
