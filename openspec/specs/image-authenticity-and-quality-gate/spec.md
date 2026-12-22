# image-authenticity-and-quality-gate Specification

## Purpose
Processes captured and uploaded item photos with background removal, quality scoring, physical-presence / anti-pic-of-a-pic verification, deeper upload forensics, and category-aware Front+Back enforcement.

## Requirements

### Requirement: Automatic background removal and detail enhancement
The system SHALL decode all uploaded and stored images through a centralized `safe_open_image()` helper enforcing `Image.MAX_IMAGE_PIXELS = 25_000_000`, promoting `DecompressionBombWarning` to an error, restricting Pillow `formats` to `["JPEG", "PNG", "WEBP", "HEIF"]`, checking header dimensions and aspect ratios (`<= 12.0`) before pixel decoding or `exif_transpose()`, hardening `pillow_heif.options` (`AUX_IMAGES=False`, `DEPTH_IMAGES=False`, `THUMBNAILS=False`, `DECODE_THREADS=1`), preserving `LA`/`P` transparency, and enforcing `max_dimension` caps on `rotate_item_image()`.

#### Scenario: Decompression bomb rejected before pixel allocation
- **WHEN** a compressed 200 KB PNG or HEIF with dimensions exceeding `25_000_000` pixels or extreme aspect ratio (`> 12:1`) is submitted
- **THEN** `safe_open_image()` inspects header metadata before decoding pixels or calling `exif_transpose()` and rejects the image with HTTP 400

#### Scenario: Preserve transparency on LA and palette PNG images
- **WHEN** a grayscale-alpha (`LA`) or indexed-transparency (`P`) PNG is processed or rotated
- **THEN** the pipeline normalizes it to `RGBA` before detail enhancement and WebP/PNG encoding without filling transparent regions with black

#### Scenario: Processing a coin photo on neutral surface
- **WHEN** a user captures or uploads a coin photo
- **THEN** the server removes the surrounding background, crops tightly with 5–8% padding around the coin perimeter, orients the coin upright, and stores the cleaned image

#### Scenario: Processing a coin or slab photo on a textured or dark mat
- **WHEN** a user captures or uploads a photo of a coin, round, slab, note, or bar on a patterned (e.g., carbon-fiber) or dark mat
- **THEN** both client-side auto-crop and server-side processing isolate the foreground collectible without latching onto background mat texture, crop with 5–8% padding around the subject so rims/borders do not touch the frame edge, and store the cleaned image

#### Scenario: Processing a slightly tilted rectangular slab, note, or proof set
- **WHEN** a user captures or uploads a rectangular collectible (slab, note, proof set, or 2x2 flip) tilted by a small angle (e.g., 1°–15°)
- **THEN** the processing pipeline detects the dominant rectangle orientation, deskews the image upright before cropping, and stores a squared-up result without clipping corners

#### Scenario: Sideways reverse coin is corrected during processing
- **WHEN** a user captures a coin Reverse (e.g. Lincoln Shield cent) rotated so denomination text is not horizontal
- **THEN** post-crop processing rotates the subject so denomination/primary legend reads upright in the stored asset

### Requirement: Physical presence and anti-pic-of-a-pic verification
The system SHALL evaluate captured and uploaded images using heuristic and AI vision checks to detect photos of screens (moiré/pixel grids, bezel/UI chrome), printed photos, or non-physical depictions.

#### Scenario: User photographs a coin displayed on a laptop monitor
- **WHEN** a photo containing screen moiré patterns or monitor bezels is submitted
- **THEN** the verification gate flags `PIC_OF_PIC` with a clear warning explaining that a physical item was not confirmed

### Requirement: Deeper forensic checks for uploaded images
The system SHALL execute `analyze_image_quality_and_forensics()` on a single downscaled copy of the image using lightweight border-strip checks (without running full `detect_subject_crop_box()` per photo on `/vision/identify`), bound `detect_coin_in_slab()` scaling (`scale <= 1.0`, aspect ratio `<= 3.5`), and restrict `detect_circular_coin()` interior distance scoring to the top-25 edge-aligned candidates on cropped float32 bounding boxes.

#### Scenario: Crafted high-edge or thin-aspect images do not cause CPU DoS
- **WHEN** an attacker uploads 4 high-frequency noise images or a `60x1600` thin image to `/vision/identify`
- **THEN** `detect_coin_in_slab()` never upscales the image, `detect_circular_coin()` evaluates interior squared distances only on top-25 cropped candidates, and forensics completes within bounded CPU time

#### Scenario: Uploading an edited or low-resolution screenshot
- **WHEN** a user uploads a low-resolution or software-edited screenshot of an auction listing
- **THEN** the upload verification returns `FLAGGED` with specific reasons (e.g., low resolution, screenshot/editing markers)

#### Scenario: Uploading an image with heavy localized specular glare
- **WHEN** a user uploads a photo where a bright specular reflection obscures a significant portion of the subject (even if overall image brightness is normal)
- **THEN** the verification gate flags the image with a clear glare warning (e.g., suggesting tilting the item or diffusing lighting) and allows the user to retake or override

#### Scenario: Uploading an image with clipped subject edges
- **WHEN** a user uploads a photo where the detected subject runs off or is clipped against two or more frame edges
- **THEN** the verification gate surfaces a non-blocking clipped-edge warning so the user can reframe or proceed intentionally

#### Scenario: Centered subject with textured background
- **WHEN** a user captures or uploads a photo where the collectible is centered safely within the frame on a textured surface (e.g. wood grain, fabric, paper) or uneven lighting
- **THEN** the verification gate verifies subject bounding box clearance and does NOT flag the photo with a clipped-edges quality warning

#### Scenario: Subject truly clipped near frame edges
- **WHEN** a user captures or uploads an image where the subject extends past the frame borders or touches edge pixels without clearance
- **THEN** the verification gate flags `clipped_edges` and advises the user to reframe with a small border

### Requirement: Category-aware Front and Back upload requirement
The system SHALL require both **Front (Obverse)** and **Back (Reverse)** images when uploading `COIN` or `PAPER` items, while permitting single-image uploads for `BAR`, `SLAB`, and `OTHER` categories.

#### Scenario: Uploading only one photo for a Coin
- **WHEN** a user selects the Upload path for a `COIN` or `PAPER` item with only one photo attached
- **THEN** the UI prompts for the missing Reverse (Back) photo before running identification and appraisal

### Requirement: Warn-and-flag override for failed checks
The system SHALL warn the user with specific findings when an image fails authenticity or quality checks, allow explicit user override to proceed, and persist `photo_verification_status` (`VERIFIED`, `FLAGGED`, `OVERRIDDEN`) on the item/photo.

#### Scenario: User overrides a verification warning for a legitimate vintage photo
- **WHEN** the verification gate flags an uploaded photo and the user clicks "Proceed Anyway"
- **THEN** the item is saved with `photo_verification_status = OVERRIDDEN` and displays an unverified-photo badge on `ItemDetailPage`

### Requirement: Idempotent backfill re-crop for existing collection photos
The system SHALL provide a management command to audit and re-process existing stored `ItemPhoto` assets using the improved deskew and padded auto-crop pipeline, updating stored image files and `width`/`height` metadata while supporting `--dry-run` and safe rollback/backup.

#### Scenario: Dry-run backfill audit on existing collection
- **WHEN** an operator runs the backfill command with `--dry-run`
- **THEN** the command reports which `ItemPhoto` records would be deskewed or tightened, plus any records skipped due to low confidence or already-tight framing, without modifying files or database rows

#### Scenario: Applying backfill re-crop to uncropped collection photos
- **WHEN** an operator runs the backfill command against stored collection photos
- **THEN** uncropped photos on textured/dark mats are deskewed and cropped with 5–8% padding, their `width` and `height` database fields are updated, and a backup of original files is retained or recoverable

### Requirement: Flip-window glare still returns a coin image
A specular hotspot on a 2x2 window SHALL NOT be the only reason a coin photo is dropped or left as the uncropped desk. Processing SHALL store a coin-centered image and SHALL surface a non-blocking glare warning.

#### Scenario: Hotspot on the mylar window
- **WHEN** a cent in a flip is uploaded and a white hotspot covers part of the window while the rim remains visible
- **THEN** the stored photo is centered on the cent and the quality result includes a glare warning the user can retake or override

#### Scenario: No coin rim found
- **WHEN** glare or blur leaves no detectable coin rim inside the flip
- **THEN** the system keeps the best available frame, warns that the coin was not isolated, and does not store an empty image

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
