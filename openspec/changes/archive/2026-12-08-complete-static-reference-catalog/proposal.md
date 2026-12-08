# Proposal

## Why

Stacker Stash already specifies a local static reference catalog (mintages, key dates, varieties/errors, banknote runs, bullion hallmarks, authentication constants), but the shipped fixtures are demo-scale (~7 coins, ~4 notes, ~5 cards) plus a handful of hardcoded series. Collectors and dealers need a complete, offline-first factual catalog so identification and enrichment are fast and thorough—without recreating a Red Book price guide.

## What Changes

- Expand the server-hosted static reference dataset from seed demos into a **complete factual catalog** for every category Stacker Stash covers (US circulating/classic by date+mint, major world bullion, paper/Goldbacks, major varieties & errors, vintage bars, ancient norms, card set indexes).
- Require **date/mint mintage rows**, **key/semi-key flags**, **physical specs** (composition, diameter, weight, edge, designer where known), and **major variety/error diagnostics** as first-class local records—not glossary-only text.
- Keep scope to **facts collectors use for ID and education**; explicitly exclude reconstructing Red Book / Greysheet / CDN wholesale price grids (those stay live BYOK or comps).
- Strengthen sync/seed pipelines so weekly/static sync loads the full curated corpus with provenance, coverage metrics, and cache invalidation.
- Expose reference lookup APIs that return complete match payloads (including variety candidates and key-date flags) for intake and UI.

## Capabilities

### New Capabilities
- `static-reference-completeness`: Completeness, coverage tiers, and licensed-safe content rules for the local factual reference corpus (what must exist locally vs stay live).

### Modified Capabilities
- `server-reference-cache`: Raise the authoritative catalog from “common seeds” to complete coverage for Stacker Stash categories; require mintage/key-date/variety/error corpora and match payloads that include those fields.
- `banknote-specs-and-catalog`: Require a complete local Friedberg/Pick / star-run / Goldback reference corpus sufficient for offline paper ID (facts only).
- `trading-card-specs-and-catalog`: Require durable local set indexes (and curated high-value card seeds) sufficient for offline franchise/set/number matching beyond weekly set-name stubs.

## Impact

- Backend: `apps/catalog/reference_models.py`, `reference_sync.py`, `reference_catalog.py`, `fixtures/reference/*`, `reference_data/*`, match APIs under `/api/v1/reference/*`
- Data volume: fixtures/DB rows grow substantially (US date/mint tables, variety catalogs); seed/sync and migration/load tooling must handle bulk upsert
- No Red Book/Greysheet price table storage; valuation remains existing live/BYOK/comps paths
- Companion change (separate OpenSpec): persist matched/enriched facts onto `CollectionItem` for one-stop user access
