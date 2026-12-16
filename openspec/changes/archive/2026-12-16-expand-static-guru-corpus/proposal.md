# Proposal: Expand static guru corpus

## Why

Identify and collection-completeness still fall through to Vision AI for many common US series gaps, world bullion/circulating majors, and flagship card checklists. Sample collection packs and incomplete memorial/modern date-mint coverage leave the local corpus short of the “guru” bar: facts offline first, AI last.

## What Changes

- Expand static reference packs to remaining US CORE series at date/mint (or year where mint-invariant) granularity, plus American Gold Eagle years and constitutional silver multipliers.
- Add world CORE packs: Maple/Libertad/Krugerrand/Britannia/Philharmonic year rows and major CA/UK/MX circulating series.
- Replace sample `seed_core_collection_packs` with full checklists derived from identify packs; include `collection_packs` in operator coverage status.
- Sync full card lists for flagship sets (Pokémon Base, MTG Alpha/Beta/Unlimited, etc.) via public APIs into `StaticCardSpec` + collection packs (facts only, no price grids).
- Raise coverage thresholds; fix packs README; keep seed/weekly sync loading all packs.

## Capabilities

- `server-reference-cache`: US/world CORE corpus depth; flagship card card-number rows.
- `static-reference-completeness`: collection_packs domain in coverage; higher CORE mins.
- `collection-completeness`: full static checklists for CORE series (not demo stubs).

## Impact

- Larger fixture packs and DB row counts after seed/weekly sync.
- Fewer Vision AI calls when OCR/hints match local rows.
- Optional Numista/public API use at sync time for fact fill; never stores price-guide grids.
