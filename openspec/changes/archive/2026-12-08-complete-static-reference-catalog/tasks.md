# Tasks

## 1. Corpus packaging and loader

- [x] 1.1 Add versioned fixture pack layout under `backend/apps/catalog/fixtures/reference/` (US series packs, `varieties_major`, bullion/hallmarks, banknotes/star runs/Goldbacks, card seeds/indexes) with `source_name` on every row, and verify a dry-run loader lists pack files without error
- [x] 1.2 Extend `reference_sync` / seed command to bulk-upsert all packs by `ref_key`, log per-domain counts in `ReferenceSyncLog`, and verify re-running sync is idempotent on a sample pack
- [x] 1.3 Define CORE/EXTENDED/INDEX coverage thresholds and expose them on reference sync/coverage status; verify status marks demo-only DB as incomplete and post-load CORE domains as complete

## 2. US coins, mintages, key dates

- [x] 2.1 Author CORE US date/mint mintage + physical-spec packs for Lincoln, Buffalo, Mercury/Roosevelt, Standing/Washington, Walking/Franklin/Kennedy, Morgan, Peace (and modern eagle year rows where design/mintage differs); verify row counts exceed prior 7-row demo and include mintage where published
- [x] 2.2 Flag key/semi-key dates in those packs (`is_key_date` / `extra_specs`); verify match or ORM lookup for 1893-S Morgan and 1909-S VDB returns `is_key_date=true` with mintage
- [x] 2.3 Add unit/integration tests that seed a minimal CORE slice and assert date+mint mintage + composition/diameter on match payload; verify tests pass

## 3. Varieties, errors, bullion, paper, cards

- [x] 3.1 Author major variety/error pack (`item_kind=VARIETY`) with parent linkage and diagnostics (1955 DDO, 1937-D Three-Legged, representative VAMs/FS); verify match payload includes variety candidates for those date/mints
- [x] 3.2 Expand bullion + vintage hallmark packs (sovereign 1 oz / fractionals, Engelhard/JM prefixes, security features); verify ASE/Maple/Krugerrand and a vintage Engelhard prefix resolve offline
- [x] 3.3 Expand banknote/Goldback/star-run packs with Friedberg/Pick and scarce runs; verify FR match, scarce star run flag, and Goldback weight resolve offline
- [x] 3.4 Ensure card set-index sync + curated iconic seeds persist durably; verify set-code resolution offline and that sync does not write TCG price grids
- [x] 3.5 Add tests for variety candidates, bullion/hallmark match, Friedberg/star-run/Goldback, and card set-index offline resolution; verify tests pass

## 4. Match layer and cache

- [x] 4.1 Update `match_static_reference` to query full DB corpus (no first-200 truncation), return mintage, `is_key_date`, physical specs, and variety candidates in the match payload; verify regression tests for Mercury 1916-D and a variety parent still pass
- [x] 4.2 Ensure weekly/static sync invalidates versioned `ref:match` cache after corpus upsert; verify cache version bumps in a unit test or sync dry-run assertion
- [x] 4.3 Document operator seed/sync steps (dev + prod) in existing ops/docs touchpoint if present, or brief module docstring; verify documented command runs locally

## Workflow follow-up

- Archive after review; apply companion OpenSpec for item persistence/enrichment afterward (or in parallel once corpus APIs are stable).
