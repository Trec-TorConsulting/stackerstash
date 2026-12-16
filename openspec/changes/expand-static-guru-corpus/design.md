# Design

## Context

Existing packs (~930 rows) cover classic US silver/nickel/cent cores plus ASE years, varieties, Goldbacks, and card indexes. Collection packs are sample stubs. Weekly sync already pulls TCG set indexes (Scryfall / Pokémon TCG / YGOProDeck). Goal: local-first guru for scan/store categories (1B world depth, 2A flagship cards); HTTP/catalog APIs OK; Vision AI last.

## Goals / Non-Goals

**Goals:** Full usable identify + completeness for US CORE + defined world CORE + flagship card checklists; derive collection packs from identify data; coverage reports include collection packs; facts-only provenance.

**Non-Goals:** Red Book/Greysheet price grids; every world date/mint ever struck; every TCG card in every set; scraping copyrighted guidebook prose.

## Decisions

1. **Generator extension module** — New `_generate_guru_extension.py` writes additional JSON packs; existing `_generate_packs.py` stays the classic CORE generator. A thin runner regenerates both and refreshes `manifest.json`.
2. **World CORE list (fixed)** — Sovereign bullion year rows: Maple Leaf, Libertad, Krugerrand, Britannia, Philharmonic (Ag/Au majors). Circulating: Canadian circulating silver/nickel majors (type+key years), UK predecimal silver type norms + modern £1/£2, Mexican circulating silver/Libertad overlap.
3. **Collection derive** — `seed_core_collection_packs` builds slots from loaded `StaticNumismaticSpec` / banknote / card rows by series (or from pack JSON offline). Sample stubs replaced.
4. **Flagship cards** — Weekly sync additionally fetches card lists for a fixed CORE set id list; upserts `card_number != SET_INDEX` rows; seeds matching `CollectionPack`s.
5. **API vs AI** — Sync-time HTTP to public TCG APIs (and optional Numista when key present) fills facts into static tables. Identify path still local → learning → AI.

## Risks

- Large row counts → keep upserts idempotent by `ref_key`; raise coverage mins carefully.
- Incomplete mintages → allow null mintage with published key dates filled; never invent prices.
