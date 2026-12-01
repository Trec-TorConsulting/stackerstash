# Tasks

- [x] Extract `JWTUserAuth(HttpBearer)` in `backend/apps/accounts/auth.py` and update `GlobalAdminAuth` in `backend/apps/accounts/admin_api.py` to extend `JWTUserAuth` directly without requiring `WorkspaceMembership` or failing on `X-Workspace-Id`.
- [x] Enforce `is_superuser` checks in `backend/apps/accounts/admin_api.py` for modifying `is_staff`, modifying superuser accounts, and granting/clearing `ADMIN_OVERRIDE` billing overrides.
- [x] Add append-only `AuditLog` model (`backend/apps/accounts/models.py` + migration) and `security.audit` structured logger, instrumenting `admin_api.py`, `accounts/api.py`, and `billing_api.py`.
- [x] Remove `admin_notes` from `DedicatedInstanceOut` and `_serialize_dedicated_instance` in `backend/apps/accounts/billing_api.py`.
- [x] Make `CertLookupCache.workspace` non-nullable with `UniqueConstraint` (`vision/models.py` + migration), require `workspace` in `vision/cache.py`, and pass `workspace=workspace` in `identify_images()` (`vision/services.py`).
- [x] Restrict `POST /api/v1/catalog/taxonomy/seed` to staff/superusers and stop `create_item`, `update_item`, and `auto_sort.py` from auto-creating global `TaxonomyNode` rows.
- [x] Add `require_editor(request)` to `trigger_spot_refresh` (`POST /api/v1/valuation/spots/refresh`) in `backend/apps/valuation/api.py`.
- [x] Replace raw `setattr` in `create_item`/`update_item` (`backend/apps/catalog/api.py`) with an explicit user-editable field allowlist, `TextChoices` enum validation, and numeric bounds (`weight_value >= 0`, `0 <= purity <= 1`, `market_value_unit >= 0`).
- [x] Add RBAC, tenant-isolation, audit-log, and mass-assignment regression tests and verify `100%` coverage.
