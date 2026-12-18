# Design

## Context

See [proposal.md](file:///Users/trecto282@cable.comcast.com/Projects/Personal/Stackers-coins-paper-collection-tracking/openspec/changes/scheduled-vault-reviews-and-image-cleanup/proposal.md) for motivation.

In the current Celery Beat schedule (`backend/config/settings.py`):
- `nightly-vault-uplift-closed-market` runs at `02:15 UTC` via `apps.catalog.vault_uplift.run_nightly_uplift_batch()`, rotating ~1/7 of active workspaces per night and reading only `CollectionPack` / `lookup_identity_from_learnings()` without invoking full static spec hydration (`apps.catalog.hydration`), physical-spec guardrails, or `LocalPriceEntry` valuation propagation.
- `reappraise-stale-items-daily` runs at `02:30 UTC` with `batch_size=25`—*before* `sync-daily-reference-baselines` (`04:00 UTC`) and `sync-daily-local-pricing` (`04:15 UTC`).
- `hourly-spot-melt-if-market-open` runs at `:08` past the hour and only recomputes melt during COMEX weekday hours (`13:00–21:00 UTC`).
- Locks exist only at field granularity (`CollectionItem.specs_provenance` `"USER"` keys and `sort_override`), while `vault_uplift.py` checks only `(item.grade and len(item.grade) > 1 and item.category == SLAB)` before rewriting `item.title`.
- `recrop_collection_photos` is a standalone management command (`backend/apps/catalog/management/commands/recrop_collection_photos.py`) with no Celery schedule, no quality/confidence-gain gate, no thumbnail regeneration, and no collector-facing undo.

## Goals / Non-Goals

**Goals:**
- Ensure KB, static reference, global learning, and `LocalPriceEntry` updates propagate deterministically (zero AI) into active vaults within ~1 hour of sync completion and in a daily post-`04:15 UTC` full vault review.
- Enforce a clear, centralized lock hierarchy (`CollectionItem.is_locked`, `ItemPhoto.is_locked`, `specs_provenance == "USER"`, and `sort_override`) across every automated task, allowing only live spot melt recomputation on whole-locked items.
- Schedule bounded, deterministic CV image cleanup with measurable-improvement gating, 30-day reversible `original_image` backups, expired backup pruning, and non-AI glare/blur flagging.
- Persist structured `VaultReviewRun` summaries and expose **Vault Review & Health** + Lock/Revert controls across Backend, Web, and Mobile.

**Non-Goals:**
- Calling Vision AI, Gemini, or any multimodal/LLM provider during hourly delta checks, daily vault reviews, or automated image cleanup.
- Altering BYOK credential isolation or leaking tenant-scoped pricing into deployment-wide tables.
- Modifying `deploy/chart/` or deployment manifests.

## Decisions

### 1. KB, Static, Learning & Pricing Revision Watermark
- **Decision**: Compute a deterministic global revision token via `compute_kb_revision()` combining:
  - The latest successful `ReferenceSyncLog` entry timestamps/IDs across `SEED`, `WEEKLY`, `DAILY`, and `PRICING` tiers,
  - Max `updated_at` across `CollectionLearningCache` and `CollectionPack` (and `LocalPriceEntry` if modified outside `ReferenceSyncLog`),
  hashed into a short canonical version string (e.g., `sha256` prefix) cached in Redis (`kb:revision:current`) and explicitly bumped whenever `run_weekly_static_sync`, `run_daily_reference_sync`, `run_daily_local_pricing_sync`, or learning writes complete.
- **Comparison**: Compare against `Workspace.last_kb_synced_version`. When mismatched, the hourly task processes outdated active workspaces in bounded batches and sets `last_kb_synced_version = current_revision` and `last_kb_synced_at = now`.
- **Alternative considered**: Per-item dirty flags across every static/pricing row. Rejected as over-coupled across dozens of `Static*` tables; a workspace-level revision watermark plus deterministic item hashing skips unchanged workspaces in O(workspaces) while keeping item scans fast and non-AI.

### 2. Celery Beat Schedule & Task Orchestration (`backend/config/settings.py`)
- **Hourly KB Delta Check (`:25` past the hour)**: `check_kb_updates_and_propagate_task` (Redis lock `lock:catalog:hourly_kb_propagate`, `timeout=600`). Detects whether `compute_kb_revision()` exceeds `Workspace.last_kb_synced_version` for active workspaces and runs deterministic non-AI propagation (static hydration, learning uplift, guardrail checks, `LocalPriceEntry` valuation refresh) in bounded workspace chunks. Keeps `hourly-spot-melt-if-market-open` (`:08`) intact for open-market spot/melt updates.
- **Daily Post-Sync Vault Review & Cleanup (`04:45 UTC`)**: `daily_vault_review_and_cleanup_task` (Redis lock `lock:catalog:daily_vault_review`, `timeout=1800`). Scheduled strictly *after* `sync-daily-reference-baselines` (`04:00 UTC`) and `sync-daily-local-pricing` (`04:15 UTC`). Executes:
  1. Full deterministic vault review across active vaults (static hydration, learning uplift, physical-spec guardrails, `LocalPriceEntry`/stale deterministic valuation refresh without AI, spot melt refresh),
  2. Bounded deterministic CV image cleanup batch (`MAX_PHOTOS_PER_RUN`, prioritizing never-cleaned or older `cleanup_pipeline_version` photos),
  3. Pruning of expired 30-day `ItemPhoto.original_image` backups,
  4. Persistence of `VaultReviewRun` and update of `Workspace.last_reviewed_at`, `last_kb_synced_at`, `last_kb_synced_version`, and `last_uplifted_at` (for backward compatibility).
- **Consolidation of legacy daily tasks**: Move/align `reappraise-stale-items-daily` (`02:30 UTC`) and `nightly-vault-uplift-closed-market` (`02:15 UTC`) into the post-`04:15 UTC` daily flow (or keep `reappraise-stale-items-daily` scheduled after `04:30 UTC` strictly for non-AI deterministic stale items when `daily_vault_review` delegates to it) so work is neither duplicated nor run with stale pre-sync pricing.

### 3. Centralized Lock Hierarchy & Enforcement Contract
- **Decision**: Introduce a shared lock helper module (e.g., `apps.catalog.locks`) providing `is_item_locked(item)`, `is_field_locked(item, field)`, and `is_photo_locked(photo)`, wired into `vault_uplift.py`, `hydration.py`, `canonical_identity.py`, `weight_and_metal.py`, `fractional_metal.py`, `valuation/services.py`, `valuation/tasks.py`, and `image_cleanup.py`.
- **Precedence rules**:
  - `CollectionItem.is_locked == True`: Freezes all automated writes to specs, title (explicitly disabling `_near_match` canonical title normalization), grade, `market_value_unit`/`low`/`high`, `valuation_source`, `taxonomy_path`/`sort_category`/`sort_subcategory`, and all attached `ItemPhoto` records. **Exception**: Live spot melt (`melt_value_unit`) MAY still be updated from current spot when `item.melt_weight_complete()` is true.
  - `specs_provenance.get(field) == "USER"`: Freezes that specific field (`title`, `mint_mark`, `market_value_unit`, `estimated_grade`, etc.) even when `item.is_locked` is `False`.
  - `CollectionItem.sort_override == True`: Freezes `sort_category`, `sort_subcategory`, and `taxonomy_path`.
  - `ItemPhoto.is_locked == True` (or parent `item.is_locked == True`): Skips automated CV image cleanup. Manual photo rotation (`rotate_item_photo`), `auto_crop=false` upload, or **Revert to Original** automatically sets `ItemPhoto.is_locked = True`.
- **Alternative considered**: Freezing melt too when `is_locked=True`. Rejected per confirmed user preference so bullion holders can protect custom premiums/specs while keeping melt values responsive to spot moves.

### 4. Deterministic CV Image Cleanup Pipeline (`apps.catalog.image_cleanup`)
- **Decision**: Define `IMAGE_CLEANUP_PIPELINE_VERSION = 1` and `evaluate_and_clean_photo(photo)` reusing existing `safe_open_image()`, `_item_shape_hint()`, `deskew_tilted_rectangle()`, `detect_subject_crop_box()`, `process_item_image()`, `generate_thumbnail()`, and `analyze_image_quality_and_forensics()`.
- **Improvement Gate** (prevents pointless re-compression of already-good photos): Apply an automated replacement **only** when the photo passes `safe_open_image()` and at least one measurable gain threshold is met without introducing edge clipping:
  - Tilt correction `abs(applied_deg) >= 1.5`, OR
  - Subject crop area reduction `>= 8%` (`(crop_w * crop_h) / (orig_w * orig_h) <= 0.92`) with subject clearance >= `3%` on all edges, OR
  - Upright content orientation fix (`90°`/`180°`/`270°` correction) with high confidence, OR
  - Missing `thumbnail` derivative (thumbnail generated without altering `image` if `image` framing is already good).
  If no framing/orientation/tilt improvement meets threshold, stamp `cleanup_pipeline_version = IMAGE_CLEANUP_PIPELINE_VERSION`, `cleaned_at = now`, `cleanup_status = "SKIPPED_ALREADY_CLEAN"` without rewriting `image` bytes.
- **Reversible 30-day backup & storage swap**:
  1. Before overwriting `photo.image`, copy existing raw bytes into `photo.original_image` (`workspaces/{ws}/items/{item}/originals/{uuid}.{ext}`) and set `original_expires_at = now + timedelta(days=30)`.
  2. Write cleaned image and regenerated `480px` WebP thumbnail, update `width`, `height`, `cleanup_pipeline_version`, `cleaned_at`, `cleanup_status = "CLEANED"`.
  3. Defer deletion of superseded active `image`/`thumbnail` files to `transaction.on_commit(...)`.
  4. Extend `ItemPhoto` `post_delete` signal to delete `original_image` alongside `image` and `thumbnail`.
- **Glare / Blur / Clipped Diagnostics**: Run `analyze_image_quality_and_forensics()` (non-AI). Record any persistent glare, severe blur, or clipped-edge warnings in `photo.verification_notes` and the workspace `VaultReviewRun` flags; never discard or blank an image.
- **Revert Action**: `POST /api/v1/catalog/items/{item_id}/photos/{photo_id}/revert` copies `original_image` back to `image`, regenerates `thumbnail`, updates `width`/`height`, deletes the replaced cleaned file on commit, clears `original_image`/`original_expires_at`, sets `cleanup_status = "REVERTED"`, and sets `is_locked = True`.

### 5. Data Model & Migrations
- **`Workspace` (`apps.accounts`)**:
  - `last_kb_synced_version = CharField(max_length=128, blank=True, default="")`
  - `last_kb_synced_at = DateTimeField(null=True, blank=True)`
  - `last_reviewed_at = DateTimeField(null=True, blank=True)`
- **`VaultReviewRun` (`apps.catalog`)**:
  - `id` (UUID PK), `workspace` (FK), `trigger` (`HOURLY_DELTA` | `DAILY_REVIEW` | `MANUAL`), `kb_version` (CharField), `started_at`, `completed_at`, `items_scanned`, `items_updated`, `items_skipped_locked`, `photos_scanned`, `photos_cleaned`, `photos_flagged`, `flags` (JSONField storing structured actionable gaps: `missing_reverse_photo`, `missing_obverse_photo`, `glare_or_blur`, `missing_cost_basis`).
- **`CollectionItem` (`apps.catalog`)**:
  - `is_locked = BooleanField(default=False, db_index=True)`
- **`ItemPhoto` (`apps.catalog`)**:
  - `is_locked = BooleanField(default=False)`
  - `original_image = ImageField(upload_to=item_photo_backup_path, max_length=255, null=True, blank=True)`
  - `original_expires_at = DateTimeField(null=True, blank=True, db_index=True)`
  - `cleanup_pipeline_version = PositiveSmallIntegerField(default=0)`
  - `cleaned_at = DateTimeField(null=True, blank=True)`
  - `cleanup_status = CharField(max_length=24, choices=CleanupStatus.choices, default=CleanupStatus.PENDING)` (`PENDING`, `CLEANED`, `SKIPPED_ALREADY_CLEAN`, `SKIPPED_LOCKED`, `FLAGGED`, `REVERTED`)

### 6. API & Client Parity (Backend + Web + Mobile)
- **Catalog API (`apps.catalog.api`)**:
  - Include `is_locked` in `ItemOut` and `ItemPatch` editable allowlist (editor/owner role required; `VIEWER` gets `403`).
  - Include `is_locked`, `has_reversible_original` (`bool(photo.original_image)` and not expired), `original_expires_at`, `cleanup_status`, `cleaned_at` in `PhotoOut`.
  - Add `PATCH /api/v1/catalog/items/{item_id}/photos/{photo_id}` (or `/lock`) to toggle `ItemPhoto.is_locked`.
  - Add `POST /api/v1/catalog/items/{item_id}/photos/{photo_id}/revert` to restore `original_image` and set `is_locked = True`.
  - Auto-set `is_locked = True` inside `rotate_item_photo` and when `upload_item_photo` receives `auto_crop=false`.
- **Reports API (`apps.valuation.reports` / `GET /api/v1/valuation/reports`)**:
  - Add a `vault_review` object to the reports payload containing `last_reviewed_at`, `last_kb_synced_at`, `latest_run` counts (`items_updated`, `photos_cleaned`, `items_skipped_locked`, `photos_flagged`), and `actionable_flags` (capped, grouped list with `item_id`, `title`, `flag_type`, `detail`).
- **Web (`frontend/`) & Mobile (`mobile/`)**:
  - Add Item Lock toggle in `ItemDetailPage.tsx` and `ItemDetailScreen.tsx` (distinct from or complementing the existing Market Value Lock).
  - Add Photo Lock toggle + **Revert to Original** button (with expiry hint when `has_reversible_original` is true) on item photo viewers in Web and Mobile.
  - Add a read-only **Vault Review & Health** card/section on Web `ReportsPage` and Mobile Reports screen displaying `last_reviewed_at`, `last_kb_synced_at`, update counts, and clickable links to flagged items.

## Risks / Trade-offs

- **Object storage growth from 30-day backups** → Mitigated by only writing `original_image` when a photo actually passes the improvement gate and is replaced, plus a daily expired-backup pruner and `post_delete` signal cleanup.
- **CV CPU spikes on Celery workers** → Mitigated by bounding `MAX_PHOTOS_PER_RUN`, using `safe_open_image()` pixel/dimension caps, Redis task locks preventing overlapping runs, and stamping `cleanup_pipeline_version` on skipped photos so they are evaluated once per pipeline version.
- **Accidental overwrite of user-curated data during KB propagation** → Mitigated by routing all writes through the centralized `apps.catalog.locks` guard and disabling `_near_match` title rewriting when `is_locked` or `specs_provenance["title"] == "USER"` is set.
- **Duplicate work between legacy uplift/stale tasks and new daily review** → Mitigated by replacing/aligning the `02:15 UTC` and `02:30 UTC` schedules with the unified `04:45 UTC` post-sync review while keeping backward-compatible function names/management commands where tests or operators invoke them.

## Migration Plan

1. Apply additive Django migrations for `Workspace`, `VaultReviewRun`, `CollectionItem.is_locked`, and `ItemPhoto` lock/backup/cleanup fields (zero-downtime defaults: `is_locked=False`, `cleanup_pipeline_version=0`).
2. Deploy updated backend services, Celery worker, and Celery Beat schedule (`settings.py`), then verify `check_kb_updates_and_propagate_task` and `daily_vault_review_and_cleanup_task` in dry-run via management command before live Beat execution.
3. Roll out Web and Mobile UI updates; backward-compatible API fields (`is_locked`, `has_reversible_original`, `vault_review`) ensure older mobile clients continue functioning seamlessly.
