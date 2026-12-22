# Spec Delta

## ADDED Requirements

### Requirement: Whole-item auto-update lock
The system SHALL persist an `is_locked` boolean flag (defaulting to `false`) on `CollectionItem`, allow editors and owners to toggle it via the item update API, and expose the lock toggle in Web and Mobile item detail views.

#### Scenario: User locks an item from item detail
- **WHEN** an editor or owner toggles the item lock on in Web or Mobile and saves
- **THEN** `PATCH /api/v1/catalog/items/{item_id}` persists `is_locked = true` and displays the locked state on subsequent loads

#### Scenario: Read-only viewer cannot toggle item lock
- **WHEN** a `VIEWER` role user opens a locked or unlocked item
- **THEN** the lock state is visible as read-only and lock mutation requests are rejected with HTTP 403

### Requirement: Photo-level lock and reversible original backup
The system SHALL persist `is_locked`, `original_image`, `original_expires_at`, `cleanup_pipeline_version`, `cleaned_at`, and `cleanup_status` on `ItemPhoto`, provide photo lock and revert endpoints, and automatically lock a photo when a user manually rotates it, uploads with `auto_crop=false`, or reverts an automated cleanup.

#### Scenario: Manual photo rotation or revert auto-locks the photo
- **WHEN** an editor rotates a photo via the rotate endpoint or clicks **Revert to Original**
- **THEN** the system persists `ItemPhoto.is_locked = true` so scheduled image cleanup skips that photo

#### Scenario: Reverting an auto-cleaned photo restores the backup
- **WHEN** an editor triggers `POST /api/v1/catalog/items/{item_id}/photos/{photo_id}/revert` while an unexpired `original_image` exists
- **THEN** the system restores `original_image` as the active `image`, regenerates the thumbnail, clears the backup fields, marks `cleanup_status = "REVERTED"`, and sets `is_locked = true`

#### Scenario: Deleting a photo removes both active and backup files on commit
- **WHEN** an `ItemPhoto` with an active `image`, `thumbnail`, and `original_image` is deleted and the transaction commits
- **THEN** the `post_delete` cleanup deletes all three files from object storage
