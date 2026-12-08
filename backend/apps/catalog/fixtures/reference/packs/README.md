# Static reference fixture packs

Versioned JSON packs for the Stacker Stash catalog. Each file is a JSON array of rows shaped like the matching static spec (`StaticNumismaticSpec`, `StaticBanknoteSpec`, or `StaticCardSpec`).

Packs are additive. The root files in the parent directory (`numismatics.json`, `banknotes.json`, `trading_cards.json`, `grading_reference.json`) stay as the original demo seed. Repeated bullion, banknote, and iconic-card `ref_key`s are copied unchanged, so an upsert of those keys is a no-op. The three famous coin keys that already exist in `numismatics.json` (`us_morgan_1893_s`, `us_lincoln_1909_s_vdb`, `us_mercury_1916_d`) keep the root title, keywords, catalog numbers, diagnostics, and physical specs, and add series notes. Their `source_name` is `US_MINT_PUBLISHED`. New date, mint, variety, and type rows use new keys.

## Layout

`manifest.json` lists every pack with a domain and a coverage tier:

- `CORE` — required US date and mint series, American Silver Eagle years, Friedberg core notes, and the Goldback state matrix
- `EXTENDED` — major varieties, sovereign bullion and vintage hallmarks, scarce star runs
- `INDEX` — durable card set stubs (`card_number` `SET_INDEX`) plus a few world Pick stubs inside the Friedberg pack

Every row has a non-empty `source_name`:

- `US_MINT_PUBLISHED` — Mint production or Mint sales figures
- `STACKER_STASH_CURATED` — hand-maintained figures, estimates, or reconciled totals
- `STATIC_SEED` — rows copied from the original demo fixtures

Physical specs for the silver classics follow the standard coin: Morgan and Peace 26.73 g, 38.1 mm, 90% silver; Mercury and Roosevelt dimes 2.50 g, 17.9 mm; Buffalo nickel 5.00 g, 21.2 mm; halves 12.50 g and 30.6 mm at 90% (Kennedy 1965–1970 is 40% silver, 11.50 g, 0.14792 oz fine); quarters 6.25 g, 24.3 mm; Lincoln wheat cents 3.11 g, 19.05 mm, 95% copper, with 1943 zinc-coated steel at 2.70 g.

## Seed command

From `backend/`:

```bash
python manage.py seed_static_reference --tier=seed
```

That command currently loads the four root JSON files via `seed_static_reference_catalog()`. It does not walk this `packs/` directory yet. When the pack loader is wired, it should read `manifest.json`, upsert each array by `ref_key`, and log per-domain counts. Re-running that upsert is safe: the same `ref_key` updates the same row.

Regenerate these JSON files after editing the tables:

```bash
python backend/apps/catalog/fixtures/reference/packs/_generate_packs.py
```

Lincoln wheat mintages are read from `_sources/lincoln_wheat_1909_1958.csv` (Bureau of the Mint pamphlet figures, with the 1909 VDB split and 1943 steel composition). Famous key dates called out in the packs include the 1893-S Morgan (100,000), 1889-CC, 1895 proof-only Philadelphia dollar, 1909-S VDB (484,000), and 1916-D Mercury dime (264,000).

The root demo key `us_fr_1600_1928_red_seal` labels Friedberg 1600 as a red-seal United States Note. In the Friedberg numbering, Fr. 1600 is the 1928 $1 silver certificate and Fr. 1500 is the red-seal $1. This pack adds `us_fr_1600_1928_silver_cert` and `us_fr_1500_1928_us_note` and leaves the root file unchanged.
