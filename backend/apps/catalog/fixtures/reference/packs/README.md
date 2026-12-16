# Static reference fixture packs

Versioned JSON packs for the Stacker Stash catalog. Each file is a JSON array of rows shaped like the matching static spec (`StaticNumismaticSpec`, `StaticBanknoteSpec`, or `StaticCardSpec`).

Packs are additive. The root files in the parent directory (`numismatics.json`, `banknotes.json`, `trading_cards.json`, `grading_reference.json`) stay as the original demo seed. Repeated `ref_key`s upsert idempotently.

## Layout

`manifest.json` lists every pack with a domain and a coverage tier:

- `CORE` — required US date/mint series (classic + memorial/shield/Jefferson/Indian/Barber/modern dollars/State-ATB), ASE/AGE years, world bullion years (Maple/Libertad/Krugerrand/Britannia/Philharmonic), Friedberg/Goldbacks, Pokémon Base checklist
- `EXTENDED` — major varieties, sovereign hallmarks, scarce star runs, world circulating majors
- `INDEX` — durable card set stubs (`card_number` `SET_INDEX`)

Every row has a non-empty `source_name` (for example `US_MINT_PUBLISHED`, `STACKER_STASH_CURATED`, `ROYAL_CANADIAN_MINT`, `POKEMON_TCG_PUBLIC` via weekly sync).

## Generators

Classic CORE tables:

```bash
python3 backend/apps/catalog/fixtures/reference/packs/_generate_packs.py
```

Guru extension (US gaps + world CORE):

```bash
python3 backend/apps/catalog/fixtures/reference/packs/_generate_guru_extension.py
```

Lincoln wheat mintages are read from `_sources/lincoln_wheat_1909_1958.csv`.

## Seed command

From `backend/`:

```bash
python manage.py seed_static_reference --tier=seed
python manage.py seed_static_reference --tier=seed --dry-run
python manage.py seed_static_reference --tier=weekly
```

`seed_static_reference_catalog()` loads root fixtures **and** every pack listed in `manifest.json` (upsert by `ref_key`), then seeds full `CollectionPack` checklists derived from that corpus. Weekly sync also pulls TCG set indexes plus flagship card checklists (Pokémon Base/Jungle/Fossil, MTG Alpha/Beta/Unlimited) without storing price grids.
