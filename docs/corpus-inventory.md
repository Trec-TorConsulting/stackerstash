# Corpus Fact Store Inventory

Every static fact store in Stacker Stash is mapped below to its canonical owner table and planned fate under `kb-foundation-2-single-source-corpus`.

## 1. Canonical Authored Corpus (`data/corpus/`)

| Store | Canonical Owner Table | Fate |
| --- | --- | --- |
| `data/corpus/sources.csv` | `sources` | Canonical source of truth |
| `data/corpus/issuers.csv` | `issuers` | Canonical source of truth |
| `data/corpus/mints.csv` | `mints` | Canonical source of truth |
| `data/corpus/types.csv` | `types` | Canonical source of truth |
| `data/corpus/specs.csv` | `specs` | Canonical source of truth |
| `data/corpus/issues.csv` | `issues` | Canonical source of truth |
| `data/corpus/estimates.csv` | `estimates` | Canonical source of truth |
| `data/corpus/aliases.csv` | `aliases` | Canonical source of truth |
| `data/corpus/field_sources.csv` | `field_sources` | Canonical source of truth |
| `data/corpus/vocabularies.json` | *(compiler vocabularies)* | Canonical controlled vocabularies |

## 2. Legacy Corpus CSVs & JSONs (`data/corpus/`)

| Store | Canonical Owner Table | Fate |
| --- | --- | --- |
| `metallurgy_specs.csv` | `specs` + `types` | Merged into canonical; runtime helper in `constants.py` |
| `coin_master_catalog.csv` | `issues` + `estimates` | Converted to canonical; retained as legacy chunk during transition |
| `us_series_master.csv` | `types` | Merged into canonical; runtime helper in `value_drivers.py` |
| `modern_bullion.csv` | `types` + `issues` | Merged into canonical |
| `world_ancient_taxonomy.csv` | `issuers` + `types` + `issues` | Lossless sync via `sync_canonical_corpus_lossless` (deleted `_sync_world_ancient_pack`) |
| `banknote_rules.csv` | `types` + `issues` | Lossless sync via `sync_canonical_corpus_lossless` (deleted `_sync_banknote_pack`) |
| `varieties_and_errors.csv` | `varieties_and_errors` | Runtime consumer: `spot_checks.py` |
| `slab_and_barcode_rules.csv` | `slab_and_barcode_rules` | Runtime consumer: `cert_patterns.py` + generated client `certRules.json` |
| `pmd_rules.csv` | `pmd_rules` | Runtime consumer: `spot_checks.py` (`load_pmd_rules`) |
| `cards_ocr.csv` | `cards_ocr` | Runtime consumer: `reference_catalog.py` (`load_cards_ocr_rules`) |
| `counterfeit_diagnostics.csv` | `counterfeit_diagnostics` | Runtime consumer: `spot_checks.py` |
| `bullion_refiners.csv` | `bullion_refiners` | Runtime consumer: `refiners.py` |
| `storage_fit.csv` | `storage_fit` | Runtime consumer: `storage_fit.py` |
| `fractional_cards.csv` | `fractional_cards` | Runtime consumer: `fractional_metal.py` |
| `collector_sets.csv` | `collector_sets` | Runtime consumer: `collection_completeness.py` (`seed_core_collection_packs`) |
| `dealer_rules.csv` | `issues` (BULLION) | **Dropped** from `TABLE_SPECS` (facts merged into bullion issues) |
| `acoustic_ping_profiles.json` | `verification_profiles` | Generated copy synced to backend, web, and mobile |
| `designation_eligibility.json` | *(grading rules)* | Generated copy synced to backend, web, and mobile |

## 3. Legacy Fixtures & Root Seeds (`backend/apps/catalog/fixtures/reference/`)

| Store | Canonical Owner Table | Fate |
| --- | --- | --- |
| `numismatics.json`, `banknotes.json`, `trading_cards.json` | `issues` + `aliases` | Ingested into canonical via `convert_to_canonical_corpus.py`; projected losslessly |
| `packs/**/*.json` (~45 additive packs) | `issues` + `aliases` | Ingested into canonical via `convert_to_canonical_corpus.py`; parity tracked in `build/corpus/parity_report.json` |

## 4. Python Reference Modules (`backend/apps/catalog/`)

| Module | Canonical Owner Table | Fate |
| --- | --- | --- |
| `reference_data/storage_fit.py` | `storage_fit` | Reads compiled chunk via `corpus_runtime.load_compiled_chunk` |
| `reference_data/cert_patterns.py` | `slab_and_barcode_rules` | Reads compiled chunk via `corpus_runtime.load_compiled_chunk` |
| `reference_data/grading.py` | `designation_eligibility.json` | Reads corpus-generated JSON |
| `reference_data/constants.py` | `metallurgy_specs` / `specs` | Corpus-backed lookup helper added |
| `reference_data/value_drivers.py` | `us_series` / `types` | Corpus-backed lookup helper added |
| `goldback.py` | `banknotes` (`GOLDBACK`) | Reads compiled chunk via `corpus_runtime.load_compiled_chunk` |
| `reference_catalog.py` (`STATIC_REFERENCE_CATALOG`) | `issues` + `cards_ocr` | Augmented from compiled chunks |

## 5. Generated Client Files (`frontend/src/data/`, `mobile/src/data/`)

| File | Source | Drift Guard |
| --- | --- | --- |
| `acousticPingProfiles.json` | `data/corpus/acoustic_ping_profiles.json` | `compile_static_corpus.py --check-drift` |
| `designation_eligibility.json` | `data/corpus/designation_eligibility.json` | `compile_static_corpus.py --check-drift` |
| `certRules.json` | `data/corpus/slab_and_barcode_rules.csv` | `compile_static_corpus.py --check-drift` |

## 6. Embedded Prompt Facts (tracked for `kb-foundation-3`)

| File | Fate |
| --- | --- |
| `backend/apps/vision/services.py` (catalog rules in identification prompts) | Scheduled for removal in `kb-foundation-3-corpus-grounded-identification` |
