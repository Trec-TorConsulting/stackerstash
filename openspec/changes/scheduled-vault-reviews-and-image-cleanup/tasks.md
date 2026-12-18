# Tasks

## 1. Data Models & Migrations

- [ ] 1.1 Add `last_kb_synced_version`, `last_kb_synced_at`, and `last_reviewed_at` fields to `Workspace` in `backend/apps/accounts/models.py`, create the Django migration, and verify `python manage.py makemigrations --check --dry-run` passes.
- [ ] 1.2 Add `CollectionItem.is_locked`, `ItemPhoto` lock/backup/cleanup fields (`is_locked`, `original_image`, `original_expires_at`, `cleanup_pipeline_version`, `cleaned_at`, `cleanup_status`), and the `VaultReviewRun` model in `backend/apps/catalog/models.py` with migrations, and extend the `ItemPhoto` `post_delete` signal to delete `original_image` on commit; verify via migration check and a model signal pytest covering `image`, `thumbnail`, and `original_image` deletion.

## 2. Centralized Lock Enforcement Layer

- [ ] 2.1 Implement `backend/apps/catalog/locks.py` (`is_item_locked`, `is_field_locked`, `is_photo_locked`) and wire it into `hydration.py`, `vault_uplift.py`, `canonical_identity.py`, `weight_and_metal.py`, `fractional_metal.py`, `valuation/services.py`, and `valuation/tasks.py`, ensuring `CollectionItem.is_locked` freezes specs, title (disabling near-canonical title normalization), grade, market value, taxonomy, and photos while still allowing live spot melt recomputation.
- [ ] 2.2 Add pytest unit tests verifying whole-item lock precedence, field-level `specs_provenance == "USER"` preservation, `sort_override` protection, disabled near-match title rewrite under lock, and continued spot melt refresh on locked bullion items; verify the test suite passes.

## 3. KB/Static/Pricing Delta Detection & Scheduled Vault Review

- [ ] 3.1 Implement deterministic KB/static/learning/pricing revision computation (`compute_kb_revision()` and Redis version bump hooks in `reference_sync.py`, `pricing_sync.py`, and `collection_learning.py`) and verify via unit tests that static, pricing, or learning updates advance the revision token.
- [ ] 3.2 Upgrade `backend/apps/catalog/vault_uplift.py` and `backend/apps/catalog/tasks.py` to add `check_kb_updates_and_propagate_task` (hourly non-AI delta propagation for workspaces behind `compute_kb_revision()`) and `daily_vault_review_and_cleanup_task` (post-`04:15 UTC` daily full deterministic vault review across static hydration, learnings, guardrails, and `LocalPriceEntry` valuation propagation, persisting `VaultReviewRun`).
- [ ] 3.3 Update `CELERY_BEAT_SCHEDULE` in `backend/config/settings.py` to schedule hourly delta propagation (`:25`) and daily post-sync vault review (`04:45 UTC`), align/consolidate pre-sync `02:15`/`02:30 UTC` uplift/stale schedules after `04:15 UTC`, add a `review_vaults` management command supporting `--dry-run`, and verify task scheduling and non-AI execution via pytest tests.

## 4. Deterministic CV Image Cleanup & Reversible Backups

- [ ] 4.1 Implement `backend/apps/catalog/image_cleanup.py` with `IMAGE_CLEANUP_PIPELINE_VERSION`, `evaluate_and_clean_photo()` (reusing `safe_open_image()`, `_item_shape_hint()`, `deskew_tilted_rectangle()`, `detect_subject_crop_box()`, `process_item_image()`, `generate_thumbnail()`, and `analyze_image_quality_and_forensics()`), measurable crop/deskew/orientation improvement gating, 30-day `original_image` backup creation, glare/blur flagging, and expired backup pruning.
- [ ] 4.2 Wire bounded CV image cleanup and expired 30-day backup pruning into `daily_vault_review_and_cleanup_task`, and add pytest tests verifying improvement gating (no-op skip stamps version without re-encoding), lock skipping, 30-day backup creation, expiry pruning without touching active images, and non-AI glare/blur flagging.

## 5. Backend Catalog & Reports APIs

- [ ] 5.1 Update `backend/apps/catalog/api.py` schemas and endpoints to expose `is_locked` on `ItemOut`/`ItemPatch`, expose `is_locked`, `has_reversible_original`, `original_expires_at`, `cleanup_status`, and `cleaned_at` on `PhotoOut`, add `PATCH /api/v1/catalog/items/{item_id}/photos/{photo_id}` (lock toggle) and `POST /api/v1/catalog/items/{item_id}/photos/{photo_id}/revert`, and auto-lock photos on `rotate_item_photo`, `auto_crop=false` upload, and revert.
- [ ] 5.2 Extend `backend/apps/valuation/reports.py` and `GET /api/v1/valuation/reports` to include the `vault_review` summary (`last_reviewed_at`, `last_kb_synced_at`, latest run counts, and actionable flags for missing photos, glare/blur, and missing cost basis), and verify API role permissions (`VIEWER` 403 on lock/revert, read-only visibility on reports) via pytest tests.

## 6. Web UI Parity (`frontend/`)

- [ ] 6.1 Update frontend TypeScript types and API client for item `is_locked`, photo `is_locked` / `has_reversible_original` / `original_expires_at` / `cleanup_status`, photo lock & revert endpoints, and `vault_review` report payload; verify `npm run typecheck` passes.
- [ ] 6.2 Add the whole-item Lock toggle and photo Lock / **Revert to Original** controls in `frontend/src/pages/ItemDetailPage.tsx` (and photo viewer), add the read-only **Vault Review & Health** card with flagged item links in `frontend/src/pages/ReportsPage.tsx`, and add Vitest tests verifying lock, revert, and reports rendering.

## 7. Mobile UI Parity (`mobile/`)

- [ ] 7.1 Update mobile TypeScript types and API client (`mobile/src/services/api.ts`) for item `is_locked`, photo lock/revert fields and endpoints, and `vault_review` report payload; verify mobile typecheck passes.
- [ ] 7.2 Add the whole-item Lock toggle and photo Lock / **Revert to Original** controls in `mobile/src/screens/vault/ItemDetailScreen.tsx`, add the **Vault Review & Health** section in the mobile Reports screen, and add Jest tests covering lock/revert mutations and reports rendering.

## 8. Integration Verification

- [ ] 8.1 Run backend (`pytest`), frontend (`npm test` / typecheck), and mobile (`npm test` / typecheck) verification suites end-to-end and confirm all checks pass with zero regressions.
