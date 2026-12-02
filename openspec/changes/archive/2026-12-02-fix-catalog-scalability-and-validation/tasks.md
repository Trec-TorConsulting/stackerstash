# Tasks: Fix Catalog Scalability, Validation, and Transactional Integrity

## 1. Scalability, Pagination, Streaming & Indexes
- [x] 1.1 Add `limit`/`offset` pagination (max 200/page) and SQL-level `tag` filtering and sorting to `list_items` in `backend/apps/catalog/api.py`.
- [x] 1.2 Convert `export_items_csv`, `export_items_json`, and `export_insurance_report` to `StreamingHttpResponse` using `.iterator(chunk_size=500)`, and update `compute_portfolio_summary()` to use SQL aggregations.
- [x] 1.3 Eliminate N+1 queries in `_assert_no_container_cycle()` and CSV import `cert_number` checks, and add `models.Index(fields=["workspace", "-created_at"])` on `CollectionItem` and `models.Index(fields=["item", "label"])` on `ItemPhoto`.

## 2. Schema Validation & Mass-Assignment Protection
- [x] 2.1 Constrain `ItemIn` and `ItemPatch` choice fields to `TextChoices` enums and add `Field(ge=0)` / `Field(ge=0, le=1)` numeric bounds.
- [x] 2.2 Replace raw `setattr` in `update_item()` with an explicit `EDITABLE_ITEM_FIELDS` allowlist blocking system-managed valuation/AI/verification fields, and fix `duplicate_item` title truncation (`240` -> `200`).

## 3. Transactional Integrity, Locking & Constraints
- [x] 3.1 Wrap all quota-consuming catalog endpoints in `transaction.atomic()` and lock the workspace owner row via `select_for_update()` inside `assert_can_add_active_items()`.
- [x] 3.2 Add a partial `UniqueConstraint` for `is_primary=True` on `ItemPhoto`, lock `CollectionItem` with `select_for_update()` during photo mutations, add a functional `Lower("cert_number")` unique constraint per workspace on `CollectionItem`, and map `IntegrityError` to HTTP 409.
- [x] 3.3 Move storage file deletions into `transaction.on_commit(...)` and add a `post_delete` cleanup signal on `ItemPhoto`.

## 4. Importer, Export & Taxonomy Hardening
- [x] 4.1 Enforce `MAX_CSV_ROWS`/`MAX_CSV_COLUMNS`, unify `import_items_csv` onto `import_mapped_csv`, apply IP-pinned HTTP transport + `safe_open_image()` in `_download_and_validate_photo()`, and update `_csv_safe_cell()` for leading whitespace/newlines.
- [x] 4.2 Restrict `POST /taxonomy/seed` to staff/superusers, stop auto-creating global `TaxonomyNode` rows from item create/update, and add regression tests for pagination, streaming, concurrency locks, and validation.
