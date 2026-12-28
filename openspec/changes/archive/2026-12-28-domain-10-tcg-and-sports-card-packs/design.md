# Design: Domain 10 — TCG & Sports Card Packs

Keep all packs facts-only (no static USD prices, no copyrighted artwork). Add `--ingest-open-bulk` flag in `scripts/compile_tcg_packs.py` to accept local snapshots of `PokemonTCG/pokemon-tcg-data`, `MTGJSON`/`Scryfall`, and `YGOPRODeck` JSON dumps when available, while deterministically generating rich baseline 8-pack manifests covering 2,500+ iconic cards offline.
