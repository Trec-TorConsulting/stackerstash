# Spec Delta

## MODIFIED Requirements

### Requirement: Native Camera Viewfinder with Real-Time Subject Detection
The mobile client SHALL provide a full-screen native camera viewfinder utilizing a hardware frame stream to detect collectible items (coins, slabs, banknotes, goldbacks, and trading cards) in real time from a top-down perspective, display corner-bracket guides and a live subject overlay when a subject is found, provide hardware zoom controls (1x, 2x, 3x presets), torch toggle with low-light prompting, selectable still flash mode (`Off` default), and show a thumbnail preview of the obverse capture during reverse capture. Detection SHALL use an on-device edge segmentation provider when available and SHALL fall back cleanly to chroma-aware geometric shape detection (coin, note, slab, card) without requiring a learned model to operate. There SHALL be no user-facing shape-mode switcher.

#### Scenario: Viewfinder detects circular coin
- **WHEN** the user points the camera top-down at a round coin or medallion
- **THEN** the native viewfinder identifies the circular subject, draws a subject overlay, and displays live sharpness, glare, and centering guidance

#### Scenario: Viewfinder detects elongated banknote or goldback
- **WHEN** the user points the camera top-down at an elongated currency note or goldback
- **THEN** the native viewfinder classifies the subject as a note and guides alignment without a shape-mode switcher

#### Scenario: Viewfinder detects trading card rectangle
- **WHEN** the user points the camera top-down at a trading card
- **THEN** the native viewfinder tracks a smoothed rounded-rectangle overlay to the outer card edges (not an inner text panel)

#### Scenario: User toggles camera hardware zoom preset
- **WHEN** the user taps the 2x or 3x zoom pill on the live viewfinder
- **THEN** the camera stream adjusts its zoom factor immediately while maintaining guide alignment, and auto-zoom stays off for that side only

#### Scenario: Reverse capture resets zoom to 1x
- **WHEN** the front photo completes and the screen advances to the back
- **THEN** zoom returns to 1x before auto-zoom evaluates the back, and the front thumbnail stays visible

#### Scenario: Capturing reverse with obverse reference thumbnail
- **WHEN** the user completes the obverse capture and proceeds to the reverse step
- **THEN** the viewfinder renders a thumbnail preview of the captured obverse photo in an unobtrusive corner pill and the zoom pill selection is 1x

#### Scenario: Chroma-aware geometric fallback runs when edge segmenter is unavailable
- **WHEN** the native viewfinder runs on a device or simulator without an active edge segmentation provider
- **THEN** live subject detection runs on downsampled YUV luma and chroma planes via the geometric detector without crashing or blocking capture

### Requirement: Guided Two-Sided Intake and Auto-Crop
The mobile client intake flow SHALL prompt sequentially for obverse (front) followed by reverse (back) captures, apply client-side dimension capping (max 2048px on the longest edge without upscaling), surface non-blocking post-capture glare warnings on Scan Review, support 90-degree photo rotation and non-destructive preview cropping, support detailed numismatic metadata fields (including graded slab certifications and valuations), and upload normalized images to the backend ingestion endpoint.

#### Scenario: Two-sided capture sequence completes
- **WHEN** the user completes the front capture of a coin
- **THEN** the intake screen displays a preview thumbnail and prompts the user to flip the item and capture the reverse face.

#### Scenario: User rotates captured photo in staging review
- **WHEN** the user taps the 90-degree rotate button on the staged photo preview
- **THEN** the photo rotates in 90-degree increments and preserves the rotated orientation for identification and upload.

#### Scenario: User catalogs graded slab item
- **WHEN** the user inspects an item in intake review and selects the slab/graded option
- **THEN** the form presents fields for grading service (PCGS, NGC, PMG, ANACS, CAC), grade value, and certificate number.

#### Scenario: AI identification provides candidate choices
- **WHEN** AI smart identification returns multiple matched candidates
- **THEN** the review screen displays an interactive candidate selector sheet allowing the user to tap and apply their preferred candidate without modal alert blocking.

#### Scenario: Post-capture glare warning appears on Scan Review
- **WHEN** a captured front or back photo exhibits localized specular glare over the subject on native Scan Review
- **THEN** Scan Review displays a non-blocking glare warning banner with a retake option while still allowing the user to proceed with identification and save.

### Requirement: Production-safe mobile camera capture, normalizeImage bounds, and temp-file cleanup
The mobile client SHALL never fall back to `'mock_photo_uri.jpg'`, never upscale `<2048px` images or exceed `2048px` longest edge in `normalizeImage` (failing closed on error), clean up temporary photo/CSV files via `tempFileRegistry`, and isolate workspace caches.

#### Scenario: Camera failure and normalizeImage handle errors safely without EXIF leaks
- **WHEN** `takePictureAsync` fails or `normalizeImage` processes a portrait or <2048px photo
- **THEN** no `'mock_photo_uri.jpg'` is injected, `<2048px` photos are not upscaled, portrait longest edge is capped at 2048px, and `manipulateAsync` errors fail closed without uploading raw EXIF GPS

#### Scenario: Temp media/CSV cleanup and workspace cache isolation
- **WHEN** a scan, rotation, CSV import, workspace switch, or logout completes
- **THEN** `tempFileRegistry` deletes ephemeral files from disk and `queryClient.clear()` purges prior workspace/account data
