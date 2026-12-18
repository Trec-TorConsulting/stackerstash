# Spec Delta

## ADDED Requirements

### Requirement: Scheduled deterministic CV image cleanup
The system SHALL run a bounded deterministic CV image cleanup pass during scheduled reviews on unlocked `ItemPhoto` records whose parent item is unlocked and whose `cleanup_pipeline_version` is below the current version, modifying the stored photo only when measurable deskew, crop, orientation, or enhancement improvement meets confidence thresholds.

#### Scenario: Photo with measurable framing or tilt gain is cleaned
- **WHEN** scheduled cleanup evaluates an unlocked photo with significant tilt or excess tabletop border that meets the crop/deskew confidence threshold
- **THEN** the system deskews, crops with 5–8% padding, orients upright, enhances detail, regenerates the `480px` WebP thumbnail, and updates `width`, `height`, `cleanup_pipeline_version`, and `cleaned_at`

#### Scenario: Already well-framed photo is not needlessly re-encoded
- **WHEN** scheduled cleanup evaluates an unlocked photo whose crop, tilt, and orientation show no improvement above threshold
- **THEN** the system preserves the existing image bytes unchanged and stamps `cleanup_pipeline_version` so it is not re-evaluated until the pipeline version increments

#### Scenario: Locked item or locked photo is skipped by cleanup
- **WHEN** scheduled cleanup encounters an `ItemPhoto` with `is_locked = true` or a parent `CollectionItem` with `is_locked = true`
- **THEN** the cleanup pass skips that photo without modifying files or metadata

### Requirement: Reversible 30-day backup and glare/blur flagging
Before overwriting a photo during automated cleanup, the system SHALL retain the pre-cleanup asset as `original_image` with a 30-day expiration, purge expired backups during daily maintenance, and flag unfixable glare, severe blur, or clipped edges for vault review without calling Vision AI or discarding the image.

#### Scenario: Automated cleanup saves a 30-day backup before replacing the image
- **WHEN** automated cleanup improves and replaces an `ItemPhoto`
- **THEN** the pre-cleanup image is saved to `original_image` with `original_expires_at` set 30 days in the future so the collector can revert in Web or Mobile

#### Scenario: Expired photo backups are pruned without touching active photos
- **WHEN** the daily cleanup pruner runs and `original_expires_at` is in the past
- **THEN** the system deletes the `original_image` file and clears backup metadata while keeping the active cleaned `image` and `thumbnail` intact

#### Scenario: Severe glare or blur is flagged without Vision AI
- **WHEN** deterministic quality forensics detects unfixable specular glare, low sharpness/blur, or clipped subject edges during scheduled cleanup
- **THEN** the system records the diagnostic flags on the photo and vault review summary without invoking Vision AI or replacing the photo with an empty asset
