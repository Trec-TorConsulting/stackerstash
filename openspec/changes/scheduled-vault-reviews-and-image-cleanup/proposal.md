# Proposal

## Why

Automated background maintenance across vaults currently lags behind knowledge-base, static specification, and local pricing updates, lacks comprehensive lock protections, and leaves image cleanup as an unscheduled manual CLI script:
- `sync-weekly-static-catalog` (Sunday `03:00 UTC`), `sync-daily-reference-baselines` (`04:00 UTC`), and `sync-daily-local-pricing` (`04:15 UTC`) update `Static*` tables, `CollectionPack` fixtures, global learnings, and `LocalPriceEntry` (logging `ReferenceSyncLog`), but none of them trigger a vault scan to propagate newly learned specs or prices into existing vault items.
- `nightly-vault-uplift-closed-market` (`02:15 UTC`) rotates only ~1/7 of vaults per night, checks `CollectionPack` learnings without running full static spec hydration or local pricing propagation, and uses a narrow certified-grade check instead of a uniform lock contract. Meanwhile `reappraise-stale-items-daily` (`02:30 UTC`) runs *before* the `04:00`/`04:15 UTC` syncs and caps at 25 items per run.
- Locking is only per-field (`CollectionItem.specs_provenance` `"USER"` entries plus `sort_override`); collectors have no whole-item lock toggle and no photo-level lock to protect curated records or photos.
- Image cleanup (`recrop_collection_photos`) is a manual operator CLI command only—it is not scheduled, does not perform orientation/detail enhancement/thumbnail regeneration, has no confidence/quality-gain gate, and offers no collector-facing reversible undo.
- Vault review outcomes and flagged data or photo gaps are not surfaced to collectors in the UI.

## What Changes

- **Whole-item and photo-level locking (Backend + Web + Mobile)**: Add `CollectionItem.is_locked` (freezes all automated updates to specs, title—disabling near-canonical `USER` title rewrites—grade, market value, taxonomy, and photos, while still allowing live spot melt recomputation) and `ItemPhoto.is_locked` (auto-set when a user manually edits/rotates a photo, uploads with `auto_crop=false`, or reverts an automated cleanup; skips scheduled image cleanup). Enforce all existing field-level `specs_provenance == "USER"` and `sort_override` locks uniformly across every automated job.
- **Hourly KB/Static/Pricing delta detection and deterministic vault propagation**: Track a deterministic knowledge-base and pricing revision watermark (incorporating `ReferenceSyncLog` successful runs across static packs, reference tables, global learnings, and `LocalPriceEntry`). Add an hourly non-AI Celery Beat task that compares the current revision against each workspace's `last_kb_synced_version` and runs deterministic spec hydration, guardrail re-evaluation, and local-pricing/valuation propagation on outdated vaults while respecting all locks. Retain the existing open-market hourly spot/melt refresh.
- **Daily post-sync full vault review and cleanup (after `04:15 UTC`)**: Reschedule and upgrade daily vault review and stale deterministic re-appraisal to run *after* the `04:00 UTC` baselines and `04:15 UTC` local pricing syncs (e.g., `04:45 UTC`), executing deterministic KB/static/learning/pricing propagation across active vaults, bounded deterministic CV image cleanup, expired 30-day photo backup pruning, and persisting a structured `VaultReviewRun` summary on the workspace.
- **Scheduled deterministic CV image cleanup with reversible 30-day backup**: Schedule a non-AI OpenCV/Pillow image review and cleanup pass tracking `ItemPhoto.cleanup_pipeline_version`, `cleaned_at`, `cleanup_status`, `original_image`, and `original_expires_at`. For unlocked photos on unlocked items below the current pipeline version, evaluate deskew, padded auto-crop (`5–8%`), upright orientation, light detail enhancement, and `480px` WebP thumbnail regeneration. Overwrite the stored photo **only** when measurable framing, deskew, or quality improvement exceeds confidence thresholds; store the pre-cleanup asset in `original_image` for 30 days; flag unfixable glare/blur without calling Vision AI; and expose a collector-facing **Revert to Original** action (Web + Mobile) that restores `original_image` and locks the photo.
- **Collector-facing Vault Review Summary & Actionable Flags (Web + Mobile)**: Persist vault review run metrics (`last_reviewed_at`, `last_kb_synced_at`, auto-updated item/photo counts, and flagged items for missing obverse/reverse photos, unfixable glare/blur, or missing cost basis), expose them via `GET /api/v1/valuation/reports`, and render a **Vault Review & Health** section in Web and Mobile.

## Capabilities

### New Capabilities
<!-- None; all changes extend existing domain capabilities. -->

### Modified Capabilities
- `vault-data-uplift`: Replace passive 7-day-only uplift rotation with hourly KB/static/learning/pricing delta detection and daily post-`04:15 UTC` non-AI vault reviews, enforce whole-item locks (with live spot melt exception) and field-level `USER` locks, and prohibit near-canonical title rewrites on locked items.
- `catalog-inventory`: Add `CollectionItem.is_locked`, `ItemPhoto.is_locked`, reversible `original_image`/`original_expires_at` backup and cleanup metadata fields, photo lock and revert endpoints, auto-locking on manual photo edits/reverts, and Web/Mobile lock & revert controls.
- `image-authenticity-and-quality-gate`: Add scheduled deterministic CV image cleanup gated by measurable quality/framing improvement, 30-day reversible backup storage and expiry pruning, and non-AI glare/blur flagging for vault review.
- `vault-reports`: Persist per-workspace vault review run summaries and expose a read-only **Vault Review & Health** summary and actionable gaps list in `GET /api/v1/valuation/reports` across Web and Mobile.

## Impact

- **Backend Models & Migrations**: `apps.accounts.models.Workspace` (`last_kb_synced_version`, `last_kb_synced_at`, `last_reviewed_at`), new `VaultReviewRun` model, `apps.catalog.models.CollectionItem` (`is_locked`), and `apps.catalog.models.ItemPhoto` (`is_locked`, `original_image`, `original_expires_at`, `cleanup_pipeline_version`, `cleaned_at`, `cleanup_status`, plus `post_delete` cleanup for `original_image`).
- **Backend Services, Tasks & APIs**: `apps.catalog.vault_uplift`, `apps.catalog.hydration`, `apps.catalog.canonical_identity`, `apps.catalog.weight_and_metal`, `apps.catalog.fractional_metal`, new `apps.catalog.image_cleanup`, `apps.catalog.tasks`, `apps.catalog.api`, `apps.valuation.services`, `apps.valuation.tasks`, `apps.valuation.reports`, `backend/config/settings.py` (`CELERY_BEAT_SCHEDULE`), and management CLI command for manual/dry-run vault review.
- **Web & Mobile Clients**: `frontend/src/pages/ItemDetailPage.tsx`, `frontend/src/pages/ReportsPage.tsx`, web photo viewer/lock/revert controls & API client; `mobile/src/screens/vault/ItemDetailScreen.tsx`, mobile photo action controls, Reports screen, and mobile API client.
