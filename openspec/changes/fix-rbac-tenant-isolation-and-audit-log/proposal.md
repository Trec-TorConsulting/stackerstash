# Proposal

## Why
The RBAC, global admin, tenant-isolation, and input-allowlist controls have several privilege-escalation, cross-tenant data leakage, and mass-assignment vulnerabilities:
1. **Admin Privilege Escalation & Broken `GlobalAdminAuth` (`P1-SEC-06`, `P1-ENT-04`)**: In `backend/apps/accounts/admin_api.py:278-287, 355-436`, any non-superuser `is_staff` user can promote arbitrary users to `is_staff=True`, strip `is_staff=False` from superusers (locking them out of `/super-admin/`), and grant free `DEDICATED` overrides. Meanwhile, `GlobalAdminAuth` (`admin_api.py:33-45`) subclasses `WorkspaceAuth`, breaking workspace-less CLI superusers and failing on foreign `X-Workspace-Id` headers.
2. **Zero Security Audit Logging (`P1-SEC-12`)**: `admin_api.py`, `accounts/api.py`, and `billing_api.py` record no immutable database audit trail or structured `security.audit` logs for admin mutations, RBAC changes, billing overrides, or security events.
3. **Cross-Tenant `CertLookupCache` & Global `TaxonomyNode` Pollution (`P3-SEC-03`, `P2-SEC-04`, `P2-SEC-07`)**: `identify_images()` (`backend/apps/vision/services.py:865-866`) calls `lookup_cert_cache()` without `workspace=workspace`, querying a shared global bucket while `CertLookupCache.workspace` (`vision/models.py:57`) is nullable (`NULL != NULL` breaks `unique_together`). In `catalog/api.py:732-743, 925-930, 1144-1152` and `auto_sort.py:659`, any workspace editor or LLM fallback can mutate the global `TaxonomyNode` table or invoke `POST /taxonomy/seed`.
4. **Internal `admin_notes` Exposure (`P1-SEC-13`)**: `DedicatedInstanceOut` (`billing_api.py:50-58, 121`) exposes internal `admin_notes` to end users via `GET /api/v1/billing/status`.
5. **Missing `require_editor` on `POST /spots/refresh` & Mass-Assignment (`P4A-SEC-03`, `P2-SEC-02`)**: `trigger_spot_refresh` (`backend/apps/valuation/api.py:32-35`) lacks `require_editor(request)`, allowing `VIEWER`s to trigger external requests and DB mutations. `create_item`/`update_item` (`catalog/api.py:1134-1135`) use raw `setattr` without a field allowlist, choice validation, or numeric bounds.

## What Changes
- Enforce strict `is_staff` vs `is_superuser` separation in `admin_api.py` (only `is_superuser` may alter `is_staff`, modify superuser accounts, or grant/clear `ADMIN_OVERRIDE` billing overrides).
- Extract `JWTUserAuth(HttpBearer)` in `accounts/auth.py` so `GlobalAdminAuth` does not require a `WorkspaceMembership` or fail on `X-Workspace-Id`.
- Add an append-only `AuditLog` model and `security.audit` structured logger recording all admin actions, RBAC/member changes, BYOK changes, billing overrides, and auth failures inside the same DB transaction.
- Make `CertLookupCache.workspace` non-nullable with `UniqueConstraint` and mandatory `workspace` parameter in `cache.py` and `services.py`.
- Restrict `POST /taxonomy/seed` to staff/superusers and prevent user/LLM inputs from creating global `TaxonomyNode` rows.
- Remove `admin_notes` from `DedicatedInstanceOut` (`billing_api.py`).
- Enforce `require_editor(request)` on `POST /api/v1/valuation/spots/refresh` (`valuation/api.py`).
- Replace raw `setattr` in `create_item`/`update_item` (`catalog/api.py`) with an explicit user-editable field allowlist, `TextChoices` validation, and numeric bounds.

## Capabilities
- `identity-tenancy` [MODIFIED]: Separate `is_staff` vs `is_superuser` privileges, decouple `GlobalAdminAuth` from `WorkspaceAuth`, add immutable `AuditLog`, and redact `admin_notes` from user billing responses.
- `vault-sharing-and-roles` [MODIFIED]: Enforce `require_editor` on `POST /api/v1/valuation/spots/refresh` so `VIEWER`s cannot trigger spot refreshes or DB mutations.
- `catalog-inventory` [MODIFIED]: Isolate `CertLookupCache` and `TaxonomyNode` mutations per tenant, restrict `POST /taxonomy/seed`, and enforce explicit field allowlists, enum validation, and numeric bounds on `create_item`/`update_item`.

## Impact
- **Backend Modules:** `backend/apps/accounts/models.py`, `backend/apps/accounts/auth.py`, `backend/apps/accounts/admin_api.py`, `backend/apps/accounts/billing_api.py`, `backend/apps/accounts/api.py`, `backend/apps/vision/models.py`, `backend/apps/vision/cache.py`, `backend/apps/vision/services.py`, `backend/apps/valuation/api.py`, `backend/apps/catalog/api.py`, `backend/apps/catalog/auto_sort.py`, `backend/apps/catalog/models.py`, migrations.
- **Tests:** Regression tests for `is_staff` privilege escalation, workspace-less superuser admin auth, `AuditLog` persistence, `CertLookupCache`/`TaxonomyNode` tenant isolation, `admin_notes` redaction, `VIEWER` rejection on `/spots/refresh`, and `update_item` mass-assignment rejection.
