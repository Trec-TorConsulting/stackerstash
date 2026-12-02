# Design

## Architecture & Decisions
1. **`is_staff` vs `is_superuser` & `GlobalAdminAuth` (`backend/apps/accounts/auth.py`, `admin_api.py`)**:
   - Extract `JWTUserAuth(HttpBearer)` validating the JWT, `is_active`, and `token_version` without requiring a `WorkspaceMembership`.
   - `WorkspaceAuth` extends `JWTUserAuth` to bind `request.workspace` and `request.workspace_role`. `GlobalAdminAuth` extends `JWTUserAuth` directly (ignoring `X-Workspace-Id` and requiring `is_staff`/`is_superuser` + MFA).
   - In `admin_api.py`: reject any modification to `target.is_superuser` unless `request.user.is_superuser`; restrict `is_staff` changes and `ADMIN_OVERRIDE` billing grants/clears to `request.user.is_superuser`.
2. **Immutable `AuditLog` (`backend/apps/accounts/models.py`, `admin_api.py`, `api.py`, `billing_api.py`)**:
   - Add `AuditLog` model (`actor`, `actor_email`, `action`, `target_model`, `target_id`, `workspace_id`, `diff`, `client_ip`, `user_agent`, `correlation_id`, `created_at`) with no update/delete APIs, plus `record_audit_event(...)` helper emitting to `security.audit` logger and persisting inside the active DB transaction.
3. **`admin_notes` Redaction (`backend/apps/accounts/billing_api.py`)**:
   - Remove `admin_notes: str` from `DedicatedInstanceOut` and `_serialize_dedicated_instance` (`billing_api.py:50-58, 121`).
4. **`CertLookupCache` & `TaxonomyNode` Tenant Isolation**:
   - Pass `workspace=workspace` in `identify_images()` (`backend/apps/vision/services.py:865-871`).
   - Require `workspace: Workspace` (raise `ValueError` if `None`) in `lookup_cert_cache` and `store_cert_cache` (`backend/apps/vision/cache.py:139-197`), migrate `CertLookupCache.workspace` to `null=False, blank=False` (purging legacy `NULL` rows), and replace `unique_together` with `UniqueConstraint(fields=["workspace", "grading_service", "cert_number"])`.
   - Restrict `POST /api/v1/catalog/taxonomy/seed` (`backend/apps/catalog/api.py:732-743`) to `is_staff`/`is_superuser`. Remove `ensure_path(..., grounded=True)` from `create_item`, `update_item`, and `auto_sort.py` LLM fallback — match existing seeded `TaxonomyNode`s read-only or store custom path strings on `item.taxonomy_path` only.
5. **`require_editor` on `/spots/refresh` & `create_item`/`update_item` Allowlist**:
   - Add `require_editor(request)` at the start of `trigger_spot_refresh` (`backend/apps/valuation/api.py:32-35`).
   - In `backend/apps/catalog/api.py:120-237, 856-932, 1106-1161`, constrain `ItemIn` and `ItemPatch` choice fields to `TextChoices`, add `Field(ge=0)` / `Field(ge=0, le=1)` bounds, remove internal fields (`ai_enrichment_pending`, `ai_confidence`, `photo_verification_status`, `photo_verification_notes`, `valuation_source`, `is_estimate`) from user-editable schemas, and replace raw `setattr` with an explicit `_EDITABLE_ITEM_FIELDS` loop.

## File-Level Plan
- `backend/apps/accounts/auth.py` & `admin_api.py`: `JWTUserAuth` split, `GlobalAdminAuth` fix, `is_superuser` guards, `AuditLog` instrumentation.
- `backend/apps/accounts/models.py`, `api.py`, `billing_api.py`: `AuditLog` model + migrations, `admin_notes` removal from `DedicatedInstanceOut`, audit event calls.
- `backend/apps/vision/models.py`, `cache.py`, `services.py`: Non-nullable `CertLookupCache.workspace` + migration, mandatory `workspace` arg.
- `backend/apps/valuation/api.py`: `require_editor(request)` on `trigger_spot_refresh`.
- `backend/apps/catalog/api.py`, `auto_sort.py`: Staff-only `/taxonomy/seed`, read-only `TaxonomyNode` matching, explicit `create_item`/`update_item` field allowlist and Pydantic enum/range validation.

## Risks & Mitigations
- **Existing `CertLookupCache` rows with `workspace=None`**: The migration deletes legacy `NULL` cache rows before altering `workspace` to `null=False`, since cache entries are ephemeral and will repopulate per workspace on next lookup.

## Verification Plan
- Tests verifying `is_staff` cannot promote/demote superusers or grant overrides, workspace-less superuser login to `/api/v1/admin/*`, `AuditLog` creation on admin/RBAC/credential mutations, `admin_notes` absence in `/billing/status`, `403` for `VIEWER` on `POST /spots/refresh`, `CertLookupCache` workspace isolation, `TaxonomyNode` isolation, and `create_item`/`update_item` field allowlist & bounds.
