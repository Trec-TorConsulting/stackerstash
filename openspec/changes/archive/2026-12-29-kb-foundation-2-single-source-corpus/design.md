# Design: One source of truth and lossless sync

## Context

Parallel stores include `data/corpus`, about 45 JSON packs, root fixtures, `reference_data/*.py`, `STATIC_REFERENCE_CATALOG`, and client copies. `_sync_world_ancient_pack` never repairs existing rows and detects metal by substrings such as `AG`. `reference_sync.py` loads world rows a second time. `us_series`, `modern_bullion`, `pmd_rules`, `dealer_rules`, `cards_ocr` and `metallurgy_specs` are unread.

## Goals / Non-Goals

**Goals:**

- Incremental migration with behavior held constant by parity tests.

**Non-Goals:**

- Rewriting matching algorithms. Moving market pricing data into the corpus.

## Decisions

### 1. Table fates

`us_series`, `modern_bullion` and `metallurgy_specs` merge into types and specifications. `pmd_rules` feeds triage and spot checks. `dealer_rules` facts move to bullion issues and the table is dropped. `cards_ocr` feeds card OCR. `storage_fit` and `collector_sets` become the runtime sources.

### 2. Direct load

Load canonical output straight into the database and delete `_sync_world_ancient_pack` and `_sync_banknote_pack`.

### 3. Generated client files

Emit JSON for both clients from the compiler so offline use needs no runtime fetch.

### 4. Prompts

Facts embedded in prompts are removed in `kb-foundation-3-corpus-grounded-identification`. Until then this change lists them in an inventory checked by CI.

### 5. Shadow compare

Run old and new sources side by side in tests before switching each module.

## Risks / Trade-offs

- **Behavior changes hidden in Python tables** → Capture parity fixtures first and review each difference.
- **Long migration** → Move one module per pull request.

## Migration Plan

1. Inventory, convert packs, switch sync, then switch modules one at a time. Each step can be reverted independently until the old path is deleted.
