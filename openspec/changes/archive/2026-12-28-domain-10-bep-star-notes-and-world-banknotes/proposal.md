# Proposal: Domain 10 — Complete BEP Star Note Matrix & 60+ World Banknote Rules

## Why
Expanding the BEP Star Note table to cover all denominations (`$1–$100`, 1928–2026) and all 12 Federal Reserve districts plus expanding `banknote_rules.csv` to 60+ world countries with security-feature counterfeit diagnostics brings offline paper-currency verification to near-complete coverage.

## What Changes
- Expand `backend/apps/catalog/fixtures/reference/packs/banknotes/us_star_runs.json` from `651` to **`1,400+`** BEP Star Note runs.
- Expand `data/corpus/banknote_rules.csv` from `92` to **`220+`** rows covering U.S. Small/Large/Fractional/National Bank Note rules and 60+ world countries with polymer/security-thread/watermark counterfeit checks and demonetization flags.

## Impact
- `scripts/expand_domain_10_corpus.py`, `backend/apps/catalog/fixtures/reference/packs/banknotes/us_star_runs.json`, `data/corpus/banknote_rules.csv`, compiled chunks, and Postgres `StaticBanknoteSpec`.
