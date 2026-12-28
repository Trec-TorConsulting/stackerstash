# Proposal

## Why
`data/corpus/world_ancient_taxonomy.csv` currently has only 28 rows, leaving major collector countries (Canada, Mexico, UK, Australia, Austria incl. 1.5 oz Philharmonic, South Africa, China, Japan, Greece, Europe, and Ancients) sparsely covered.

## What Changes
- Expand `data/corpus/world_ancient_taxonomy.csv` from 28 to 130+ clean-room rows covering 25+ countries and ancient eras with exact weights, alloys, diameters, `asw_agw_ozt`, mintmarks, and OCR keywords.
- Recompile `stackerstash_corpus.sqlite.gz` and sync `packs/numismatics/corpus_world_and_ancient.json` via `compile_static_corpus.py`.

## Capabilities
### Modified Capabilities
- `static-reference-completeness`: Expanded world and ancient coinage coverage across 25+ countries and eras.

## Impact
- `data/corpus/world_ancient_taxonomy.csv`
- `backend/apps/catalog/fixtures/reference/packs/numismatics/corpus_world_and_ancient.json`
- Compiled corpus bundles
