# Design

## Approach
Generate a clean-room, deterministic expansion of `data/corpus/coin_master_catalog.csv` covering major U.S. Mint series (Lincoln Wheat/Memorial/Shield, Indian Head, Buffalo, Jefferson, Mercury, Roosevelt, Standing Liberty, Washington/State/ATB/Women/Semiquincentennial 2022–2026, Walking Liberty, Franklin, Kennedy, Morgan, Peace, Eisenhower, SBA, Sacagawea, ASE, AGE, Pre-1933 Gold).

During `seed_static_reference_catalog()`, join `coin_master_catalog.csv` rows onto matching `StaticNumismaticSpec` rows (by `series_name` + `year` + `mint_mark`, or create missing canonical rows with `ref_key`) to populate `mintage`, `survival_estimate_total`, `survival_estimate_ms65`, and `is_key_date`.

In `enrich_item_from_new_corpus_fields()`, add a cached fallback index over compiled `coin_master_catalog.json` matching `(normalized_series, year, mint_mark)`.
