# Proposal: Domain 10 — Expanded TCG & Sports Card Packs (8 Packs / 2,500+ Cards)

## Why
Expanding opt-in card packs from 6 packs (768 cards) to 8 packs (2,500+ cards adding NHL and Soccer), expanding `cards_ocr.csv` to 120+ set-code rules, adding optional `--ingest-open-bulk` ingestion for open TCG datasets, and ensuring PSA/BGS/SGC/CGC/TAG cert rules are present closes the remaining gap in collectible card coverage.

## What Changes
- Upgrade `scripts/compile_tcg_packs.py` with optional `--ingest-open-bulk` CLI support and expand bundled facts-only packs to 8 packs / **2,500+ cards** (`pokemon` 600+, `mtg` 450+, `yugioh` 300+, `sports_nfl` 300+, `sports_mlb` 300+, `sports_nba` 250+, `sports_nhl` 150+, `sports_soccer` 150+).
- Expand `data/corpus/cards_ocr.csv` from `31` to **`120+`** set-code/OCR rules.
- Ensure `data/corpus/slab_and_barcode_rules.csv` covers `PSA`, `BGS`, `SGC`, `CGC`, and `TAG` card grading cert rules.

## Impact
- `scripts/compile_tcg_packs.py`, `backend/apps/catalog/fixtures/reference/compiled/tcg_packs/*`, `data/corpus/cards_ocr.csv`, `data/corpus/slab_and_barcode_rules.csv`.
