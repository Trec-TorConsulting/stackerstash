# Corpus Checklists

Named checklists define what corpus coverage means in Stacker Stash, replacing retired minimum row-count floors (`COVERAGE_THRESHOLDS` / `min_rows`).

## Directory Layout

```text
data/corpus/checklists/
├── sample_reviews.json
├── us_coins/
│   ├── core.csv
│   └── target_expansion.csv
├── varieties/
│   └── core.csv
├── bullion/
│   └── core.csv
├── world_coins/
│   └── core.csv
├── banknotes/
│   └── core.csv
├── star_runs/
│   └── core.csv
├── goldbacks/
│   └── core.csv
├── cards/
│   └── core.csv
├── grading/
│   └── core.csv
└── collection_packs/
    └── core.csv
```

## Checklist File Format

Each `.csv` file starts with metadata comment lines followed by a 5-column header:

```csv
# tier: required
# domain: us_coins
# source: coin_master_catalog
# description: Core U.S. coin facts verified against NGC and U.S. Mint
entry_id,match_json,expected_json,citation_publisher,citation_locator
morgan_1893_s,"{""ref_key"": ""kd_morgan_dollar_1893_s""}","{""original_mintage"": ""100000"", ""key_date_tier"": ""KEY_DATE""}",NGC,https://www.ngccoin.com/coin-explorer/united-states/dollars/morgan-dollars-1878-1921/17222/1893-s-1-ms/
roosevelt_1949_s,"{""ref_key"": ""kd_roosevelt_dime_1949_s""}","{""original_mintage"": ""13510000""}",NGC,https://www.ngccoin.com/redirects/coin-explorer/15093/
```

### Metadata Headers
- `# tier:` — `required` (fails the build and marks domain incomplete when any entry is missing or fails) or `target` (reported for progress without failing the build).
- `# domain:` — Domain key reported in `manifest.json` and `/api/v1/catalog/reference/coverage/`.
- `# source:` — Dataset evaluated by the compiler (`coin_master_catalog`, `varieties_and_errors`, `world_ancient`, `banknotes`, `bullion_refiners`, `cards_ocr`, `slab_and_barcode_rules`, `modern_bullion`, `us_series`, `tcg_packs`, `packs:<relpath>`, `db:<model>`, or `collection_packs`).
- `# description:` — Short human-readable summary.

### Columns
- `entry_id` — Stable identifier returned in `missing_ids` and `failing_entries`.
- `match_json` — JSON object of exact field values locating the target record.
- `expected_json` — Optional JSON object of expected field values. Each mismatch reports both `expected` and `actual`.
- `citation_publisher` — Originating publisher confirming the expected fact.
- `citation_locator` — URL or bibliographic locator.

## Citations

Every published row in `data/corpus/*.csv` and `backend/apps/catalog/fixtures/reference/packs/**` MUST carry non-empty `citation_publisher` and `citation_locator` values. The compiler rejects:
- Missing/empty citation fields.
- Bureau of Engraving and Printing citations on Goldbacks or non-U.S. banknotes.
- ANS / Nomisma citations on modern bullion or post-1800 world coins.
- U.S. Mint citations on non-U.S. coins or trading cards.

## Quarantine Workflow

High-risk retained classes (unreviewed variety attributions, unverified 2021+ mintages, unverified star note runs, unreviewed sports cards) live under `data/corpus/quarantine/`, which `scripts/compile_static_corpus.py` never reads. Republish a quarantined row only after individual review and citation.

## Sample Reviews

`data/corpus/checklists/sample_reviews.json` records the review status of every published dataset:

```json
{
  "schema_version": 1,
  "max_error_rate": 0.05,
  "reviews": {
    "coin_master_catalog": {
      "dataset": "coin_master_catalog",
      "review_mode": "sample",
      "population_size": 1060,
      "sample_size": 106,
      "errors_found": 0,
      "error_rate": 0.0,
      "max_error_rate": 0.05,
      "status": "passed",
      "reviewed_on": "2026-12-29",
      "reviewer": "kb-fix-2-audit",
      "notes": "Post-purge audit fixes applied."
    }
  }
}
```

Any published dataset missing a passing entry or exceeding `max_error_rate` fails the corpus build.
