# Proposal

## Why
Opt-in TCG packs (`pokemon.json`, `mtg.json`, `yugioh.json`) are currently 450-byte stubs with 5–8 cards each, and no Sports Card checklists exist for Topps/Panini NFL, MLB, or NBA cards.

## What Changes
- Upgrade `scripts/compile_tcg_packs.py` to compile 6 facts-only opt-in card packs with verified SHA-256 hashes:
  - `pokemon.json` (250+ cards incl. complete Base Set 102/102 + flagship chases)
  - `mtg.json` (120+ cards incl. Alpha/Beta/Unlimited, Modern, Commander staples)
  - `yugioh.json` (80+ cards incl. LOB, MRD, MRL, PSV, meta staples)
  - `sports_nfl.json` (100+ cards — Topps, Panini Prizm/Optic/Select/Donruss/Mosaic incl. Jalen Hurts `#167`)
  - `sports_mlb.json` (100+ cards — Topps/Chrome/Bowman/Prizm incl. Shohei Ohtani `#153`)
  - `sports_nba.json` (80+ cards — Panini Prizm/Optic/Select)
- Expand `data/corpus/cards_ocr.csv` with sports card set prefixes and OCR rules.
- Support optional `--fetch-open-bulk` flag in `compile_tcg_packs.py` for full upstream bulk compilation.

## Capabilities
### Modified Capabilities
- `trading-card-specs-and-catalog`: Substantial opt-in TCG and Sports Card packs served with SHA-256 manifests.

## Impact
- `scripts/compile_tcg_packs.py`
- `data/corpus/cards_ocr.csv`
- `backend/apps/catalog/fixtures/reference/compiled/tcg_packs/`
- `frontend/src/lib/tcgPacks.ts`, `mobile/src/utils/tcgPacks.ts`
