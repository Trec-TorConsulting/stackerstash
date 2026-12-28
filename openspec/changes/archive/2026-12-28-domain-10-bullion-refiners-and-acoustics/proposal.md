# Proposal: Domain 10 — Complete Bullion Refiners, Assay Dims & Acoustic Ping Targets

## Why
Expanding the bullion refiner registry to 450+ LBMA Good Delivery (active & former), sovereign mint, vintage pour, and alternative-metal bar rows—paired with acoustic ping frequency targets across major bullion coins and rounds—powers instant offline caliper, SG, and acoustic verification.

## What Changes
- Expand `data/corpus/bullion_refiners.csv` from `242` to **`450+`** rows with exact `L × W × T` mm dimensions, assay card notes, and security features (Veriscan, Kinebar, MintID NFC, micro-engraving), mirrored to `backend/apps/catalog/reference_data/bullion_refiners.csv`.
- Expand acoustic ping frequency profiles in `backend/apps/catalog/reference_data/authentication.py` to cover major sovereign gold/silver/platinum coins and bullion rounds.

## Impact
- `scripts/expand_domain_10_corpus.py`, `data/corpus/bullion_refiners.csv`, `backend/apps/catalog/reference_data/bullion_refiners.csv`, `backend/apps/catalog/reference_data/authentication.py`.
