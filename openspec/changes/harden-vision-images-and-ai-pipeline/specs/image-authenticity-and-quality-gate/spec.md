# image-authenticity-and-quality-gate Delta Specification

## MODIFIED Requirements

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
