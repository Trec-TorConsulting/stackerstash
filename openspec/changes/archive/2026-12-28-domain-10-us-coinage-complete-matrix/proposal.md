# Proposal: Domain 10 — Complete U.S. Coinage & Survival Matrix (1793–2026)

## Why
The U.S. Coinage corpus currently holds 1,040 rows. Expanding to a complete 2,600+ row date/mintmark/strike matrix covering early copper through 2026 Semiquincentennial releases and modern bullion proofs ensures every major U.S. series carries authoritative mintage, survival estimate, and conditional-rarity context.

## What Changes
- Expand `data/corpus/coin_master_catalog.csv` from `1,040` to **`2,600+`** rows across all classic and modern U.S. series (Half Cents, Large Cents, Flying Eagle/Indian/Lincoln Cents, 2c/3c/Shield/V/Buffalo/Jefferson Nickels, Bust/Seated/Barber/Mercury/Roosevelt Dimes, 20c/Bust/Seated/Barber/SLQ/Washington/State/ATB/AWQ/2026 Quarters, Halves, Dollars, Classic Commemoratives, Pre-1933 Gold branch mints, and Modern Bullion ASE/AGE/APE/Buffalo 1986–2026).
- Populate `original_mintage`, `survival_estimate_total`, `survival_estimate_ms`, `key_date_tier`, and conditional-rarity diagnostics on every row with zero static USD prices.

## Impact
- `scripts/expand_domain_10_corpus.py`, `data/corpus/coin_master_catalog.csv`, compiled chunks, and Postgres `StaticNumismaticSpec`.
