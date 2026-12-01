# Change: Fix Catalog Scalability, Validation, and Transactional Integrity

## Why

Audit Pod 2 (`pod2_backend_catalog_importer.md`) and Pod 4A (`pod4a_backend_valuation.md`) identified 4 High and 6 Medium scalability, validation, and concurrency defects in `backend/apps/catalog/`:

1. **Unbounded Queries, In-Memory Exports & N+1 Loops (`P2-PERF-01`, `P2-PERF-02`, `P4A-PERF-02`):** `list_items` (`backend/apps/catalog/api.py:810-829`) loads the entire workspace queryset into Python memory to filter `tag` and sort without pagination; `export_items_csv`, `export_items_json`, and `export_insurance_report` materialize full exports in memory; `_assert_no_container_cycle` (`api.py:570-578`) and CSV imports run N+1 queries; `CollectionItem` lacks `(workspace, -created_at)` and `ItemPhoto` lacks `(item, label)` indexes.
2. **Mass-Assignment & Missing Choice/Range Validation (`P2-SEC-02`):** `ItemIn` and `ItemPatch` (`api.py:120-237, 1134-1135`) accept raw `str` for `TextChoices` fields, omit numeric bounds (`weight_value >= 0`, `0 <= purity <= 1`, `market_value_unit >= 0`), and use raw `setattr` allowing callers to forge internal fields (`ai_enrichment_pending`, `ai_confidence`, `photo_verification_status`, `valuation_source`, `is_estimate`).
3. **TOCTOU Quota Bypass, Non-Atomic Deletes & Concurrency Races (`P2-SEC-03`, `P2-SEC-08`, `P2-REL-02`):** Quota-consuming endpoints lack `transaction.atomic()` + `select_for_update()` on the workspace owner; `delete_item` and `bulk_delete_items` delete media files *before* transaction commit; `ItemPhoto` lacks a partial unique constraint for `is_primary=True` and `CollectionItem` lacks a case-insensitive `Lower("cert_number")` unique constraint.
4. **SSRF, CSV DoS/Formula Bypasses & Global Taxonomy Mutation (`P2-SEC-01`, `P2-SEC-05`, `P2-SEC-06`, `P2-SEC-07`, `P2-QUAL-01`):** `_download_and_validate_photo` (`importer.py:556-606`) is vulnerable to DNS rebinding; CSV preview/import lacks row/column caps and duplicates `import_items_csv`; `export_items_csv` misses leading-space/newline formula prefixes; `duplicate_item` truncates to 240 chars on a 200-char column; any `EDITOR` can mutate global `TaxonomyNode` rows.

## What Changes

- Add server-side `limit`/`offset` pagination (max 200/page) and SQL-level `tag`/sort evaluation to `list_items`, and convert `export_items_csv`, `export_items_json`, and `export_insurance_report` to `StreamingHttpResponse` with `.iterator(chunk_size=500)`.
- Eliminate N+1 queries in `_assert_no_container_cycle()` and CSV imports, and add composite indexes on `CollectionItem(workspace, -created_at)` and `ItemPhoto(item, label)`.
- Enforce `TextChoices` enum validation, numeric range bounds (`ge=0`, `0 <= purity <= 1`), and an explicit user-editable field allowlist in `ItemIn`/`ItemPatch` (replacing raw `setattr`).
- Wrap quota-consuming mutations in `transaction.atomic()` with `select_for_update()` on the owner row, defer storage file deletions to `transaction.on_commit(...)` with an `ItemPhoto` `post_delete` signal, and add partial `is_primary=True` + functional `Lower("cert_number")` unique constraints catching `IntegrityError` as HTTP 409.
- Harden CSV imports/exports (IP-pinned photo downloads, row/column caps, shared `import_mapped_csv` path, 200-char title truncation, leading-whitespace CSV formula escaping) and restrict global `TaxonomyNode` seeding/creation.

## Impact

- **Affected Specs:** `catalog-inventory` (MODIFIED)
- **Affected Code:** `backend/apps/catalog/{models.py,api.py,importer.py}`, `backend/apps/accounts/models.py`, `backend/apps/valuation/services.py`
- **Migrations:** Required for `CollectionItem` (`(workspace, -created_at)` index, `Lower("cert_number")` unique constraint) and `ItemPhoto` (`(item, label)` index, partial `is_primary=True` unique constraint).
