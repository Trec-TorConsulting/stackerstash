# Design: Fix Catalog Scalability, Validation, and Transactional Integrity

## Context

Audit Pods 2 and 4A (`pod2_backend_catalog_importer.md`, `pod4a_backend_valuation.md`) identified scalability bottlenecks (unbounded ORM loads, N+1 queries, missing indexes), input validation gaps (mass assignment, unvalidated enums/ranges), and concurrency/transactional defects (TOCTOU quota races, pre-commit file deletions, missing DB constraints).

## Key Architectural Decisions

### 1. Server-Side Pagination, Streaming Exports & Indexes
- **`list_items` (`catalog/api.py`):** Add `limit: int = Query(50, ge=1, le=200)` and `offset: int = Query(0, ge=0)` (or paginated envelope), push `tag` filtering and sorting to Django ORM `.order_by(...)`, and avoid unindexed `JSONField` `icontains` full scans.
- **Streaming Exports:** Replace in-memory list/CSV/JSON materialization in `export_items_csv`, `export_items_json`, and `export_insurance_report` with `StreamingHttpResponse` iterating `qs.iterator(chunk_size=500)`.
- **N+1 & Indexes:** Load `(id, parent_id)` in one query in `_assert_no_container_cycle()`, preload `cert_number`s in one query before CSV import loops, use SQL `aggregate()`/`values().annotate()` in `compute_portfolio_summary()`, and add `models.Index(fields=["workspace", "-created_at"])` on `CollectionItem` and `models.Index(fields=["item", "label"])` on `ItemPhoto`.

### 2. Strict Schema Validation & Mass-Assignment Prevention
- Constrain `ItemIn` and `ItemPatch` enum fields using `CollectionItem` `TextChoices` / `Literal` types and numeric fields with `Field(ge=0)` / `Field(ge=0, le=1)` (`purity`).
- Replace raw `setattr(item, field, value)` in `update_item` with an explicit `EDITABLE_ITEM_FIELDS` allowlist excluding system-managed fields (`ai_enrichment_pending`, `ai_confidence`, `photo_verification_status`, `photo_verification_notes`, `valuation_source`, `is_estimate`).

### 3. Transactional Integrity, Locking & Constraints
- **Quota Locking:** Wrap `create_item`, `update_item`, `duplicate_item`, `bulk_update_items`, `import_items_csv`, and `import_mapped_csv` in `transaction.atomic()` and lock `User.objects.select_for_update()` inside `assert_can_add_active_items()`.
- **Media Deletion:** Capture storage keys before DB delete and invoke `storage.delete(...)` inside `transaction.on_commit(...)`, plus a `post_delete` signal on `ItemPhoto` for cascade deletes.
- **DB Constraints:** Add `UniqueConstraint(fields=["item"], condition=Q(is_primary=True), name="uniq_primary_photo_per_item")` on `ItemPhoto` (with `CollectionItem.objects.select_for_update()` on photo mutations) and `UniqueConstraint(F("workspace"), Lower("cert_number"), condition=Q(cert_number__gt=""), name="uniq_ws_lower_cert_number")` on `CollectionItem`, mapping `IntegrityError` to HTTP 409.

### 4. Importer, Export & Taxonomy Hardening
- Reuse the IP-pinned `httpx.HTTPTransport` and `safe_open_image()` pixel/format checks in `_download_and_validate_photo()`, enforce `MAX_CSV_ROWS = 5000` and `MAX_CSV_COLUMNS = 100`, unify `import_items_csv` onto `import_mapped_csv`, fix `duplicate_item` title truncation (`200`), escape leading whitespace/newline formula triggers in `_csv_safe_cell`, and restrict `POST /taxonomy/seed` to staff/superusers without auto-creating global `TaxonomyNode` rows from item mutations.
