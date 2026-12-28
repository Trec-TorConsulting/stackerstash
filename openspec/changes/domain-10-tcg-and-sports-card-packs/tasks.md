# Tasks: Domain 10 — TCG & Sports Card Packs

- [x] 1. Upgrade `scripts/compile_tcg_packs.py` with optional `--ingest-open-bulk` flag and expand bundled output to 8 packs / 2,500+ cards (adding `sports_nhl` and `sports_soccer`; 2,856 cards).
- [x] 2. Expand `data/corpus/cards_ocr.csv` to 120+ set-code/OCR rules (163 rules) and ensure `PSA`, `BGS`, `SGC`, `CGC`, and `TAG` rules exist in `data/corpus/slab_and_barcode_rules.csv` (13 rules).
- [x] 3. Recompile packs and static corpus and verify Postgres `StaticCardSpec` sync.
