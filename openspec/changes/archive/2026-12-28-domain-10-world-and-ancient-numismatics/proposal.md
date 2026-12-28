# Proposal: Domain 10 — Expanded World & Ancient Numismatics (60+ Countries)

## Why
The world & ancient taxonomy currently contains 149 rows. Expanding to 400+ rows across 60+ countries plus structured Greek, Roman Republican/Imperial, Byzantine, and Medieval European legends aligned with ANS Nomisma.org open concepts dramatically strengthens non-U.S. offline identification.

## What Changes
- Expand `data/corpus/world_ancient_taxonomy.csv` from `149` to **`400+`** clean-room rows covering 60+ countries/regions and major ancient rulers, mints, and obverse legends.
- Ensure all rows compile cleanly and sync into Postgres `StaticNumismaticSpec` via Phase 0.

## Impact
- `scripts/expand_domain_10_corpus.py`, `data/corpus/world_ancient_taxonomy.csv`, compiled chunks, and Postgres `StaticNumismaticSpec`.
