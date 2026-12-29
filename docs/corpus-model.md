# Canonical Corpus Model

Stacker Stash models collectible knowledge across coins, bullion, banknotes, and trading cards using a layered, source-attributed canonical schema under `data/corpus/`.

## Layered Entities

Every entity uses a deterministic, opaque, prefixed 26-character Crockford Base32 ULID-shaped identifier (`<prefix>_<26 chars>`). Correcting a descriptive field (mintage, title, notes) never changes the identifier.

| Table | CSV | ID Prefix | Role |
| --- | --- | --- | --- |
| `sources` | `data/corpus/sources.csv` | `src_` | Registered source with publisher, title, locator, license, retrieval date, and permitted uses (`allow_storage`, `allow_redistribution`, `allow_offline`, `share_alike`, `attribution_text`). |
| `issuers` | `data/corpus/issuers.csv` | `iss_` | Sovereign nations, historical empires, currency authorities, and TCG publishers. |
| `mints` | `data/corpus/mints.csv` | `mnt_` | Mint facilities with historical operating ranges (`year_start`, `year_end`). |
| `types` | `data/corpus/types.csv` | `typ_` | Design family / denomination series with optional BCE/range dates. |
| `specs` | `data/corpus/specs.csv` | `spc_` | Physical specification (metal, fineness, weight, dimensions, edge, size class) for a dated period. Unknown values stay empty. |
| `issues` | `data/corpus/issues.csv` | `isu_` | Individual collectible issue unique on `(issuer_id, type_id, year, year_start, year_end, inscribed_date, mint_id, design, finish, variant_key, language)`. |
| `estimates` | `data/corpus/estimates.csv` | `est_` | Estimated figures (e.g., survival counts) stored strictly apart from factual fields with `estimator`, `estimate_date`, and `basis`. |
| `aliases` | `data/corpus/aliases.csv` | *(alias key)* | Maps legacy `ref_key` and retired IDs to canonical entity IDs. |
| `field_sources` | `data/corpus/field_sources.csv` | *(composite)* | Per-field source overrides when one field (e.g., `mintage`) comes from a different source than its record. |

## Partial Dates, BCE, and Aggregates

- `year`, `year_start`, and `year_end` accept negative integers for BCE dates (e.g., `-211` to `-208` with `is_bce=true`).
- `inscribed_date` and `strike_period` separate the date shown on the object from when it was actually struck (e.g., restrikes).
- `is_undated=true` marks undated issues.
- `is_aggregate=true` marks summary/series records; aggregate records MUST NOT carry issue-level facts such as a single `mintage`.

## Controlled Vocabularies

All controlled values are defined in `data/corpus/vocabularies.json`:
- `asset_classes`, `metals`, `finishes`, `error_classes`, `review_statuses`, `licenses`, `estimate_kinds`, `size_classes`, and `metal_densities_g_cm3`.

## Provenance, Review, and Licensing

- Every record references a registered `source_id` in `sources.csv`.
- Only `REVIEWED` records (with non-empty `reviewer` and ISO `review_date`) are published into compiled output. `DRAFT` and `RETRACTED` rows are excluded and counted in `manifest.json["excluded_counts"]`.
- Sources with `allow_storage=false` fail compilation.
- Sources with `allow_redistribution=false` or `allow_offline=false` are omitted from public/offline bundles (`build/corpus/`) and retained strictly under `server_only/`.
- Sources with `share_alike=true` are emitted into separate `share_alike_<table>` chunks with `attributions` recorded in `manifest.json`.

## Unknown Facts

Unknown facts stay empty (`""` in CSV, `NULL` in SQLite/Postgres, `null` in JSON APIs). Never substitute defaults such as `0.999` purity or `SMALL` size class.

## Example Record

```json
{
  "sources": [
    {
      "source_id": "src_01JEXAMPLE0000000000000001",
      "publisher": "U.S. Mint",
      "title": "Historical Coin Production Records",
      "locator": "https://www.usmint.gov/",
      "license": "PUBLIC_DOMAIN",
      "retrieval_date": "2026-12-29",
      "allow_storage": "true",
      "allow_redistribution": "true",
      "allow_offline": "true",
      "share_alike": "false",
      "attribution_text": "",
      "registered_reviewer": "example-reviewer"
    }
  ],
  "issuers": [
    {
      "issuer_id": "iss_01JEXAMPLE0000000000000001",
      "name": "United States",
      "iso_code": "US",
      "entity_kind": "SOVEREIGN",
      "year_start": "1792",
      "year_end": "",
      "parent_issuer_id": "",
      "source_id": "src_01JEXAMPLE0000000000000001",
      "citation_locator": "issuer:united-states",
      "review_status": "REVIEWED",
      "reviewer": "example-reviewer",
      "review_date": "2026-12-29"
    }
  ],
  "mints": [
    {
      "mint_id": "mnt_01JEXAMPLE0000000000000001",
      "issuer_id": "iss_01JEXAMPLE0000000000000001",
      "name": "Carson City Mint",
      "mint_mark": "CC",
      "city": "Carson City",
      "year_start": "1870",
      "year_end": "1893",
      "source_id": "src_01JEXAMPLE0000000000000001",
      "citation_locator": "mint:carson-city",
      "review_status": "REVIEWED",
      "reviewer": "example-reviewer",
      "review_date": "2026-12-29"
    }
  ],
  "types": [
    {
      "type_id": "typ_01JEXAMPLE0000000000000001",
      "issuer_id": "iss_01JEXAMPLE0000000000000001",
      "asset_class": "COIN",
      "name": "Morgan Silver Dollar",
      "denomination": "1 Dollar",
      "year_start": "1878",
      "year_end": "1921",
      "era": "",
      "is_aggregate": "false",
      "source_id": "src_01JEXAMPLE0000000000000001",
      "citation_locator": "type:morgan-dollar",
      "review_status": "REVIEWED",
      "reviewer": "example-reviewer",
      "review_date": "2026-12-29"
    }
  ],
  "specs": [
    {
      "spec_id": "spc_01JEXAMPLE0000000000000001",
      "type_id": "typ_01JEXAMPLE0000000000000001",
      "year_start": "1878",
      "year_end": "1921",
      "metal_type": "SILVER",
      "fineness": "0.900",
      "composition": "90% Ag, 10% Cu",
      "weight_g": "26.73",
      "weight_tolerance_g": "0.259",
      "diameter_mm": "38.1",
      "thickness_mm": "2.4",
      "width_mm": "",
      "height_mm": "",
      "edge_type": "Reeded",
      "size_class": "",
      "source_id": "src_01JEXAMPLE0000000000000001",
      "citation_locator": "spec:morgan-1878-1921",
      "review_status": "REVIEWED",
      "reviewer": "example-reviewer",
      "review_date": "2026-12-29"
    }
  ],
  "issues": [
    {
      "issue_id": "isu_01JEXAMPLE0000000000000001",
      "type_id": "typ_01JEXAMPLE0000000000000001",
      "spec_id": "spc_01JEXAMPLE0000000000000001",
      "issuer_id": "iss_01JEXAMPLE0000000000000001",
      "mint_id": "mnt_01JEXAMPLE0000000000000001",
      "asset_class": "COIN",
      "title": "1889-CC Morgan Silver Dollar",
      "year": "1889",
      "year_start": "",
      "year_end": "",
      "inscribed_date": "",
      "strike_period": "",
      "is_bce": "false",
      "is_undated": "false",
      "mint_mark": "CC",
      "design": "",
      "finish": "BUSINESS",
      "variant_key": "",
      "language": "",
      "denomination": "1 Dollar",
      "mintage": "350000",
      "is_aggregate": "false",
      "catalog_numbers_json": "{}",
      "source_id": "src_01JEXAMPLE0000000000000001",
      "citation_locator": "1889-CC Morgan",
      "review_status": "REVIEWED",
      "reviewer": "example-reviewer",
      "review_date": "2026-12-29"
    }
  ],
  "estimates": [
    {
      "estimate_id": "est_01JEXAMPLE0000000000000001",
      "issue_id": "isu_01JEXAMPLE0000000000000001",
      "estimate_kind": "SURVIVAL_TOTAL",
      "value": "20000",
      "estimator": "Example Reference",
      "estimate_date": "2026-12-29",
      "basis": "Illustrative example estimate",
      "source_id": "src_01JEXAMPLE0000000000000001",
      "citation_locator": "estimate:1889-CC",
      "review_status": "REVIEWED",
      "reviewer": "example-reviewer",
      "review_date": "2026-12-29"
    }
  ],
  "aliases": [
    {
      "alias_key": "us_morgan_1889_cc",
      "canonical_id": "isu_01JEXAMPLE0000000000000001",
      "entity_kind": "ISSUE",
      "reason": "legacy ref_key"
    }
  ],
  "field_sources": []
}
```
