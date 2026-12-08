# Tasks

## 1. Schema and shared hydration

- [x] 1.1 Add `is_key_date` (or documented equivalent) on `CollectionItem` with migration and include it in provenance-aware updates; verify migrate applies on SQLite and field defaults safely
- [x] 1.2 Extend `_merge_enriched_specs` / new `hydrate_item_from_sources` to merge STATIC/transition, paper catalog/serial, variety attributions (unambiguous only), card external ids, then PCGS/Numista/AI without overwriting USER; verify unit tests cover USER win, static-over-AI, and ambiguous VAM non-write
- [x] 1.3 Persist `variety_candidates` (attributes or JSON) when multiple candidates exist; verify GET returns candidates for UI selection

## 2. API and identify → save path

- [x] 2.1 Expose variety/error, Friedberg/Pick, `fancy_serial_tags`, `is_key_date`, and candidates on `ItemIn`/`ItemOut` (and create/patch mapping); verify API tests assert round-trip
- [x] 2.2 Include static `specs`, `is_key_date`, and variety candidates on identify candidate payloads; verify vision identify tests for a static-matched coin include diameter/composition/mintage when present on the match
- [x] 2.3 On item create from scan/intake, copy candidate specs through hydrate helper (server-side safety net); verify create-from-candidate test persists mintage/composition with STATIC provenance

## 3. Appraisal, paper, and backfill

- [x] 3.1 Wire appraisal to call hydrate with static match before external/AI merges; verify appraisal test fills empty diameter from static when BYOK absent and prefers static mintage over AI
- [x] 3.2 Persist fancy-serial analyzer + Friedberg/Pick static match onto paper items during save/appraisal; verify banknote item stores tags and Friedberg
- [x] 3.3 Add workspace backfill command/API (dry-run + apply, chunked) that hydrates empty non-USER fields; verify dry-run reports and apply updates a fixture item’s empty mintage without touching USER fields
- [x] 3.4 Add appraisal/backfill tests for key-date persistence from corpus flag; verify `is_key_date` true after hydrate for a known key-date fixture

## 4. Client surfaces

- [x] 4.1 Update frontend `Item` types, NumismaticSpecsCard, and BanknoteSpecsCard to show/edit key-date, variety attributions, mintage/physical specs provenance, Friedberg/Pick, fancy serial tags; verify component tests render hydrated values
- [x] 4.2 Update Scan review / ScanAdd to display enrichable specs and variety candidates before save; verify coverage test asserts specs fields are submitted when confirmed
- [x] 4.3 Update mobile item detail / scan review parity for the same fields via shared API; verify mobile tests or typed client mapping includes the new keys

## Workflow follow-up

- Prefer applying after or alongside `complete-static-reference-catalog` so hydration has a deep corpus; hydration remains valuable on the current seed corpus alone.
- Archive after review when implementation and tests are green.
