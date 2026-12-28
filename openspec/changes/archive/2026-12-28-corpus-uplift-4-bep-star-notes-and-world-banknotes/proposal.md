# Proposal

## Why
The BEP Star Note table (`us_star_runs.json`) is sparse (missing 1957-B Silver Cert Star Note runs and many modern FRN print runs), and `data/corpus/banknote_rules.csv` only has 28 rows.

## What Changes
- Expand `backend/apps/catalog/fixtures/reference/packs/banknotes/us_star_runs.json` to 250+ public BEP Star Note print-run rows (1928–2024 across `$1–$100`, Silver Certs incl. 1935/1957/1957-A/1957-B and FRNs A–L).
- Expand `data/corpus/banknote_rules.csv` from 28 to 80+ rows covering U.S. note series, all 12 Goldback states, and major world banknotes (China, Canada, UK, Euro, Japan, Mexico, Germany, Switzerland, Australia, Zimbabwe, Venezuela).
- Normalize series-year matching (`1957-B` vs `1957B` vs `1957`) and denomination matching (`$1` vs `1`) in `lookup_star_note_run()`.

## Capabilities
### Modified Capabilities
- `banknote-specs-and-catalog`: Comprehensive BEP Star Note rarity lookup and expanded world banknote rules.

## Impact
- `backend/apps/catalog/fixtures/reference/packs/banknotes/us_star_runs.json`
- `data/corpus/banknote_rules.csv`
- `backend/apps/catalog/reference_data/banknote_guru.py`
