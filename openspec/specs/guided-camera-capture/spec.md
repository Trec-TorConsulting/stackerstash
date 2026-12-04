# guided-camera-capture Specification

## Purpose
Provides a CoinSnap-style live camera viewfinder with alignment reticles, zoom controls, real-time framing/sharpness/lighting guidance, and a guided Front-to-Back capture sequence.

## Requirements

### Requirement: Live alignment reticle and zoom controls
The system (PWA and native mobile clients) SHALL provide a live camera viewfinder with alignment reticles and hardware zoom controls (1x, 2x, 3x presets and continuous zoom fallback). The **PWA** SHALL use category-adaptive reticles (circular for coins/rounds, 5:7 rounded rectangle for trading cards, vertical rectangle for slabs/bars, and wide rectangle for paper currency). The **native mobile** Guided Scan screen SHALL render a **fixed circular coin reticle** (no live auto-shape morphing and no user-facing Coin / Note / Slab / Card shape-mode switcher strip). Torch / step badge controls SHALL remain tappable without being covered by a mode strip.

#### Scenario: Opening guided camera for a coin
- **WHEN** a user selects "Take Photo" or "Guided Scan" for a coin
- **THEN** the live viewfinder opens with a centered circular reticle, zoom slider/presets, and torch toggle (when supported by device hardware)

#### Scenario: Native fixed coin reticle without mode pills
- **WHEN** a user opens native Scan Capture
- **THEN** framing uses corner brackets only (no dashed ring), no Coin / Note / Slab / Card shape-mode pills appear, and torch / step badge controls remain tappable

#### Scenario: User switches zoom level in viewfinder
- **WHEN** a user taps the 2x zoom button in the viewfinder
- **THEN** the camera viewfinder applies 2x zoom smoothly without shifting reticle center

#### Scenario: Category-adaptive shape hints sent to intake
- **WHEN** photos are captured under circular (coin), card/slab (rect), or currency (note) reticle geometries
- **THEN** the mobile client sends the specific `shape_hint` to the photo upload API with `remove_background=true` so server-side precision cutout activates automatically

### Requirement: Real-time framing, sharpness, and lighting guidance
The viewfinder SHALL analyze video frames client-side before capture and display live guidance pills for subject centering, focus sharpness, and lighting exposure.

#### Scenario: Camera detects blur or low light before shutter
- **WHEN** the live preview frame is excessively blurry or underexposed
- **THEN** the viewfinder displays a non-intrusive hint (e.g., "Hold steady — focus blurry" or "Move to brighter light") and highlights the reticle amber until quality improves

#### Scenario: Visual edge alignment verification
- **WHEN** the item is properly centered within the reticle
- **THEN** the reticle border transitions to a vibrant green indicator signaling optimal framing for high-precision background extraction

### Requirement: Guided Front and Back capture flow
The camera flow SHALL guide the user to capture **Front (Obverse)** first, display an auto-cropped local preview when enabled, show a persistent thumbnail of the front capture while framing **Back (Reverse)**, allow 90-degree rotational adjustment during staging review, while allowing single-photo completion for bars or slabs, retaining the normalized uncropped capture for authoritative server-side vault trimming unless the user manually crops or undoes auto-crop.

#### Scenario: Capturing Front and Back of a raw coin
- **WHEN** the user captures the Front (Obverse) photo with auto-crop enabled
- **THEN** the camera locks a preview thumbnail, advances the prompt to "Now capture Back (Reverse)", and retains the normalized uncropped original for upload with `auto_crop=true`

#### Scenario: Reviewing and rotating staged photo
- **WHEN** the user reviews staged captures on mobile and taps the rotate action
- **THEN** the selected photo orientation rotates by 90 degrees clockwise and updates the preview thumbnail

### Requirement: Graceful fallback when camera API is unavailable
The system SHALL fall back to native `<input type="file" capture="environment">` when `getUserMedia` is denied or unsupported by the browser.

#### Scenario: User denies camera permission
- **WHEN** the browser rejects `getUserMedia` permission
- **THEN** the UI displays a concise fallback message and offers the native camera/file picker without blocking intake

### Requirement: Live subject bounding-box feedback
The **PWA** guided camera viewfinder SHALL evaluate frames on-device and display a live smoothed subject overlay aligned to the rendered camera viewport without lateral displacement or margin drift, adapting geometry to the detected subject shape (circle, card, slab/bar, note). The **current native Expo CameraView Guided Scan** SHALL NOT render a live subject bounding overlay driven by competing still samples on the capture camera.

#### Scenario: Subject detected in viewfinder (PWA)
- **WHEN** the live camera preview detects a collectible item inside the frame on a capable client
- **THEN** the viewfinder renders a bounding overlay positioned over the detected subject matching the visible preview crop and updates its visual state when framing is locked

#### Scenario: Coin tracking closes in on centered coin (PWA)
- **WHEN** a circular coin is centered in the camera frame with uneven background shadows or holding fingers along the margin on a capable client
- **THEN** the live subject bounding box centers over the coin and closes in around its rim rather than drifting or sticking to the frame's right margin

#### Scenario: No subject detected (PWA)
- **WHEN** the live camera preview detects no foreground subject on a capable client
- **THEN** no live subject overlay is rendered and the advisory pill prompts the user to place an item in frame

#### Scenario: Shape mismatch without mode-switch prompt
- **WHEN** a detected subject’s aspect conflicts with the current auto-derived reticle geometry on a capable client
- **THEN** the UI prompts the user to reframe the item (not to switch a shape mode), and Guided lock continues once the detected geometry and reticle are compatible

#### Scenario: Native Expo CameraView omits live subject overlay
- **WHEN** a user opens native Guided Scan on Expo CameraView without a frame-processor pipeline
- **THEN** no live subject bounding overlay is rendered from still-sample analysis on the capture camera

### Requirement: Smoothed subject tracking across frames
The guided camera SHALL smooth the detected subject bounding box across consecutive evaluation ticks and detect subject motion between ticks.

#### Scenario: Minor frame-to-frame jitter
- **WHEN** the detected subject bounding box shifts slightly between consecutive 200ms ticks
- **THEN** the smoothed bounding box dampens the jitter and does not falsely treat the subject as moving

### Requirement: Robust foreground detection on textured or shadowed surfaces
The subject detector SHALL isolate foreground collectibles using 2D connected-component saliency analysis, morphological hole filling to capture flat/reflective coin fields, border margin exclusion, and center-distance weighting to eliminate perimeter shadows and hand interference.

#### Scenario: Uneven border lighting or hand near edge
- **WHEN** a coin, bar, slab, card, or note is centered over a textured mat or wood surface with a shadow or finger along one edge
- **THEN** the detector still identifies the centered collectible without losing the subject, splitting circular rims into disjoint slivers, or falsely clipping the entire frame

#### Scenario: Coin with reflective or smooth central field
- **WHEN** a shiny bullion round or coin with a reflective flat field is placed in frame
- **THEN** hole-filling and connected component analysis treat the coin as a unified circular subject rather than fragmented edge pieces

### Requirement: Reliable Auto-Snap for shiny collectibles
On soft-assist / frame-stream capable guided cameras (notably the **PWA**), the system SHALL treat Guided / Auto-Snap as a **subject-aware lock**, not a wall-clock countdown. Lock progress SHALL advance only while a collectible is detected, shape-compatible with the current reticle geometry, sufficiently centered, acceptably sharp, free of severe motion between evaluation ticks, and not blocked by severe underexposure or subject-obscuring glare. Auto-Snap SHALL trigger capture when lock reaches completion under those gates, while still tolerating minor specular highlights and a brief single-tick flicker. The **current native Expo CameraView Guided Scan** SHALL NOT enable Guided / Auto-Snap still sampling on the capture camera; manual shutter is the sole capture trigger.

#### Scenario: Steady locked item triggers Auto-Snap (PWA)
- **WHEN** Auto-Snap / Guided is enabled on a capable client and a collectible remains detected, shape-locked, centered, sharp, and steady across the lock window without severe glare
- **THEN** the camera automatically captures the frame without requiring a manual shutter press

#### Scenario: Timer alone does not fire shutter
- **WHEN** Auto-Snap / Guided is enabled but no collectible is detected or lock gates fail
- **THEN** the shutter does not fire solely because wall-clock time elapsed

#### Scenario: Single-tick metric flicker during lock
- **WHEN** Auto-Snap lock progress is advancing and a single evaluation tick briefly drops steadiness or sharpness
- **THEN** lock progress pauses or steps back gracefully rather than immediately resetting to zero

#### Scenario: Subject motion resets lock
- **WHEN** the detected subject moves substantially between evaluation ticks or leaves the reticle while Guided is enabled
- **THEN** lock progress decays or resets and auto-capture is withheld until the subject is re-acquired and steadied

#### Scenario: Native Expo CameraView has no Guided still autosnap
- **WHEN** a user opens native Guided Scan on Expo CameraView without a frame-processor pipeline
- **THEN** no Guided / Auto-Snap still-analysis loop runs on the capture camera and photos are taken only via manual shutter or library import

### Requirement: Native hardware-assisted Guided lock
On native iOS (and Android when equivalent APIs exist), Guided mode SHALL bias continuous autofocus and exposure toward the detected subject region when available, and MAY momentarily lock AF/AE while lock progress is high, without preventing the user from cancelling Guided or using the manual shutter.

#### Scenario: Focus tracks detected subject
- **WHEN** Guided is enabled and a subject bounding region is available
- **THEN** the camera focus/exposure interest point tracks toward that region so the still capture is sharp on the collectible rather than the desk background

#### Scenario: Manual shutter always available
- **WHEN** Guided lock is incomplete or disabled
- **THEN** tapping the manual shutter still captures immediately

### Requirement: Capture-time glare and clipped-edge warnings
The guided camera and intake staging flow SHALL evaluate captured or staged frames for localized specular glare over the subject and clipped subject edges, surfacing a clear non-blocking warning and retake prompt when detected.

#### Scenario: Heavy glare detected on a captured or staged photo
- **WHEN** a user captures or stages a photo with severe specular glare obscuring the coin, capsule, or slab surface
- **THEN** the UI displays a glare warning badge/banner on the staged photo recommending a retake with angled lighting, while still allowing the user to proceed if desired

#### Scenario: Clipped subject detected on a captured or staged photo
- **WHEN** auto-crop analysis detects that the subject is clipped against the frame border
- **THEN** the UI keeps the original frame uncropped and displays a concise framing hint ("Subject near edge — reframe for full border") so the user can retake before saving

### Requirement: Mobile-optimized client upload encoding and dimension cap
The client capture, auto-crop, and upload normalization pipeline SHALL cap output dimensions at `1600` pixels on the longest edge and encode uploads at `0.82–0.84` quality (using `image/webp` when supported by the browser canvas, with `image/jpeg` fallback).

#### Scenario: Guided camera capture produces compact upload
- **WHEN** the guided camera captures a frame
- **THEN** the resulting upload file is bounded to at most `1600` pixels on its longest edge and encoded at `0.82–0.84` quality

#### Scenario: Client auto-crop respects mobile dimension and quality bounds
- **WHEN** client-side auto-crop crops a high-resolution photo from the camera or file picker
- **THEN** the cropped output is capped at `1600` pixels on its longest edge and encoded at `0.82–0.84` quality

#### Scenario: Upload normalization compresses medium-sized picker photos
- **WHEN** a user selects a JPEG, PNG, or WebP photo larger than `350,000` bytes
- **THEN** the client normalizes and compresses it to at most `1600` pixels at `0.82–0.84` quality before upload

### Requirement: Preview-only client auto-crop with server-authoritative upload
When auto-crop is enabled during intake, the client SHALL treat client-side edge-detection cropping as a non-destructive local preview and AI identification input while uploading the normalized uncropped original with `auto_crop=true` (sequentially with `OBVERSE` before `REVERSE` per item), and SHALL send `auto_crop=false` only when the user manually crops/rotates, clicks Undo Auto, or disables auto-crop.

#### Scenario: Client auto-crop succeeds during intake staging
- **WHEN** the user captures or selects an item photo with auto-crop enabled and does not manually adjust or undo the crop
- **THEN** the staging UI displays the client auto-cropped preview (and uses it for AI identification), while saving the item uploads the normalized uncropped original with `auto_crop=true` so the server performs category-aware trimming, deskewing, and Obverse/Reverse size alignment

#### Scenario: Batch cataloging preserves preview identification and sequential server symmetry
- **WHEN** the user runs Batch Catalog on paired items with auto-crop enabled
- **THEN** AI identification runs on the staged preview images, and photo uploads send each photo's normalized uncropped original with `auto_crop=true` sequentially (`OBVERSE` before `REVERSE` per item) so server-side sibling size alignment runs

#### Scenario: User opens manual crop/rotate on a preview-cropped photo
- **WHEN** the user opens the manual crop/rotate editor on a staged photo that had a client auto-crop preview applied and confirms custom framing
- **THEN** the editor loads the uncropped original (when available) so any edge clipped in the preview can be recovered, and saving uploads the user-framed image with `auto_crop=false`

#### Scenario: User clicks Undo Auto on a preview-cropped photo
- **WHEN** the user clicks Undo Auto on a staged photo
- **THEN** the client restores the uncropped original for preview and uploads it with `auto_crop=false` so the server respects the user's explicit request to keep the full frame uncropped

#### Scenario: User disables auto-crop
- **WHEN** the user toggles auto-crop off during intake
- **THEN** the client skips client-side auto-crop preview and uploads the normalized uncropped image with `auto_crop=false`

### Requirement: Unobstructed camera viewfinder presentation and explicit activation
The intake camera experience SHALL initialize video streaming only upon explicit user activation, provide an unobstructed live video preview without opaque darkening overlays or overlapping primary action controls, and support dedicated full-screen guided modal scanning.

#### Scenario: User explicitly activates camera from intake
- **WHEN** a user navigates to the Scan & Add intake interface
- **THEN** camera video streaming remains inactive until the user clicks an activation action, preventing unprompted browser permission requests

#### Scenario: Unobstructed live viewfinder preview
- **WHEN** the live camera preview is active in the intake interface
- **THEN** alignment guides render with transparent corner brackets without an opaque outer shadow vignette, and capture and close controls render outside the live video frame

#### Scenario: Launching full-screen guided camera modal from intake
- **WHEN** a user initiates a guided camera scan from the intake interface
- **THEN** the system launches a full-screen guided capture modal with category-adaptive reticles, real-time framing, zoom, flash/torch controls, and dual-side capture guidance

### Requirement: First-class trading card shape detection and framing
The guided camera and live frame evaluation engine SHALL classify detected items matching standard trading card physical aspect ratios (0.64–0.78 or 1.28–1.56) and corner radii as `card`, display a dedicated "Detected: Trading Card" indicator, and support auto-capture lock.

#### Scenario: Auto-detecting a trading card in viewfinder
- **WHEN** a user holds a standard sports card or TCG card inside the Auto-Detect viewfinder
- **THEN** the system classifies the shape as `card`, displays "Detected: Trading Card", and frames the item with the card reticle

### Requirement: Accessible modal exit and capture cancellation
The guided camera modal SHALL provide accessible ways to exit and cancel capture at any point without taking a photo, including a prominent thumb-reachable "Cancel" action in the primary controls area, keyboard `Escape` dismissal, and top-right close action.

#### Scenario: User cancels capture from the bottom control bar
- **WHEN** a user opens guided camera and clicks or taps the "Cancel" button in the bottom control bar
- **THEN** the camera stream stops immediately, the modal closes, and the user returns to the intake form without capturing or staging photos

#### Scenario: User presses Escape key on desktop
- **WHEN** the guided camera modal is open and the user presses the `Escape` key on the keyboard
- **THEN** the camera stream stops and the modal closes cleanly

### Requirement: Non-destructive PWA intake and server-delegated edge extraction
The PWA camera intake SHALL stage and display photos non-destructively without applying irreversible or clipped client-side canvas crops, delegating precision edge-detection, circular/rectangular contour extraction, and tilt deskewing to the server-authoritative OpenCV processing pipeline (`auto_crop=true`), while offering an optional interactive manual crop adjustment tool during staging review.

#### Scenario: PWA camera capture of coin or slab
- **WHEN** a user captures a coin or graded slab in the PWA camera viewfinder
- **THEN** the staged photo preserves the full capture resolution and frame boundary without clipping edges, queues the photo with server auto-crop enabled, and displays an unclipped staging preview

#### Scenario: Optional manual crop adjustment in PWA staging
- **WHEN** a user taps "Adjust Crop" on a staged photo in the PWA review step
- **THEN** the interface renders an interactive rectangular crop overlay allowing the user to reposition and resize the crop boundary before submission

### Requirement: Reticle ROI Framing and Background-Free Cutout Mode
The guided camera capture system SHALL bound the capture region using the active viewfinder reticle Region of Interest (ROI) and support background-free cutout extraction so that captured collectible images eliminate distracting tabletop surfaces, reflections, and shadow fringes.

#### Scenario: Mobile camera captures coin inside circular reticle
- **WHEN** the mobile client captures a coin aligned within the circular reticle
- **THEN** the client passes the category shape hint (`coin`) and `remove_background=true` to the ingestion endpoint, producing an anti-aliased circular cutout with transparent background.

#### Scenario: Mobile camera captures slab or note inside rectangular reticle
- **WHEN** the mobile client captures a graded slab, paper banknote, or trading card within the rectangular reticle
- **THEN** the client passes the corresponding shape hint (`rect` or `note`) and `remove_background=true`, producing a clean rectangular crop devoid of table surfaces.

### Requirement: Soft-assist readiness without Guided mode
On **PWA** viewfinders (and future native clients with a true frame stream), the system SHALL evaluate subject presence, centering, sharpness, and lighting and signal soft-assist readiness with a green reticle and haptic pulse when gates pass, while leaving the shutter under manual user control. Soft-assist SHALL NOT require Guided / Auto-Snap to be enabled. The **current native Expo CameraView Guided Scan** SHALL NOT implement soft-assist via competing `takePictureAsync` still sampling on the capture camera.

#### Scenario: Green and haptic on good framing (PWA)
- **WHEN** a collectible is detected, centered in the reticle, acceptably sharp, and adequately lit on a soft-assist-capable client
- **THEN** the reticle transitions to green and the client fires a single haptic pulse (when hardware supports haptics) without capturing a photo

#### Scenario: Manual shutter always available
- **WHEN** soft-assist is green or not green
- **THEN** the user can still press the shutter to capture immediately

#### Scenario: Soft-assist without Guided toggle
- **WHEN** Guided / Auto-Snap is off or unavailable on a soft-assist-capable client
- **THEN** soft-assist green/haptic still operates from the same readiness gates

#### Scenario: PWA still-frame sampling
- **WHEN** the PWA cannot sustain continuous video analysis at native quality
- **THEN** the PWA SHALL sample still frames often enough to drive soft-assist with the same green/haptic contracts, documenting any cadence difference as a camera limitation only

#### Scenario: Native Expo CameraView skips soft-assist still loops
- **WHEN** a user opens native Guided Scan on Expo CameraView without a frame-processor pipeline
- **THEN** the client does not run soft-assist still sampling on the capture camera and keeps the reticle in a static style while the manual shutter remains available

### Requirement: On-green identification trigger
When soft-assist readiness has been sustained for a short steady window on a soft-assist-capable client, the client SHALL capture a downscaled still and invoke Vision identification for piece-level candidates, display a non-blocking candidate chip in the viewfinder, and MUST NOT block or replace the manual shutter. The **current native Expo CameraView Guided Scan** SHALL NOT run on-green identify-during-preview.

#### Scenario: Steady green triggers identify (PWA)
- **WHEN** soft-assist remains green for the configured steady window on a soft-assist-capable client
- **THEN** the client sends a downscaled still to identify and shows the top candidate label when confidence warrants

#### Scenario: Identify failure does not block capture
- **WHEN** on-green identify fails or returns low confidence
- **THEN** the viewfinder remains usable and the shutter continues to work

#### Scenario: Native Expo CameraView skips on-green identify
- **WHEN** a user frames an item on native Guided Scan without a frame-processor pipeline
- **THEN** the client does not capture preview stills for identify-during-preview and identification remains an Intake Review concern

### Requirement: Native Guided Scan basics capture loop
The **native mobile** Scan Capture screen SHALL present a live camera preview with soft corner-bracket framing (no dashed ring), torch toggle (when hardware supports it), zoom controls, and a manual shutter that drives the Front→Back capture sequence. The capture camera SHALL NOT run soft-assist still sampling, Guided / Auto-Snap still sampling, on-green identify-during-preview, or live reticle shape morphing on the same `CameraView` session used for shutter capture. Capture screen modules SHALL NOT import `scan/assist/*` helpers.

#### Scenario: Manual shutter captures without competing stills
- **WHEN** a user taps the shutter on native Scan Capture
- **THEN** the client captures via a single `takePictureAsync` (or equivalent) without concurrent soft-assist or Guided still-analysis loops on that camera session

#### Scenario: Capture package isolation from assist helpers
- **WHEN** the Capture screen module is loaded
- **THEN** it does not import soft-assist, guided lock, preview analysis, or camera-metrics assist modules

#### Scenario: Intake receives coin shapeMode
- **WHEN** Front and Back captures complete on native Scan Capture
- **THEN** the client navigates to Scan Review with `shapeMode: coin` while still allowing the user to edit category on review

### Requirement: Native Scan Capture uses corner-bracket framing only
The **native mobile** Capture screen SHALL frame the subject with four soft L-shaped corner brackets only. It SHALL NOT render a dashed circular (or rectangular) border ring, live pulse scale animation on a lock ring, or any chrome that implies subject tracking without a frame-processor pipeline.

#### Scenario: Corner brackets without dashed ring
- **WHEN** a user opens native Scan Capture
- **THEN** the viewfinder shows corner brackets as the sole geometric alignment guide and no dashed circular reticle border is visible

#### Scenario: Capture route naming
- **WHEN** the Scan tab opens or resets the capture stack
- **THEN** the root capture route is `Capture` (not `GuidedScan`) and review is `ScanReview`

### Requirement: Fresh native Scan camera entry
The native app SHALL open a fresh Scan Capture Front (obverse) camera whenever the user selects the Scan tab or chooses “Scan Next” after a successful save from Scan Review, discarding any mid-flow reverse step or review screen left on the Scan stack.

#### Scenario: Scan tab always opens fresh Capture
- **WHEN** a user presses the Scan tab while Scan Review or a reverse capture step is on the Scan stack
- **THEN** the Scan nested stack resets to Capture at the Front step with a new session token

#### Scenario: Scan Next after save opens fresh Capture
- **WHEN** a user saves an item from Scan Review and taps Scan Next
- **THEN** navigation resets to Capture at the Front step rather than popping back to a prior reverse/review state

### Requirement: Web Worker CV pipeline and iOS Safari 16.7MP canvas safety
The system SHALL execute `evaluateFrameMetrics` and `detectSubjectInRgba` inside a dedicated Web Worker with `Transferable` buffers, cap all canvases below 16,000,000 pixels, and release `ImageBitmap` and canvas backing stores in `finally` blocks.

#### Scenario: Live viewfinder and auto-crop run off the main thread
- **WHEN** `GuidedCameraModal` analyzes live frames or `ScanAddPage` runs `autoCropImageFile`
- **THEN** pixel processing runs in `vision.worker.ts` using `O(N)` histogram medians and inlined neighbor checks without blocking UI interactions

#### Scenario: High-resolution iPhone photo cropped or rotated without iOS Safari OOM
- **WHEN** a user crops or rotates a 24MP–48MP photo via `renderCroppedRotatedImage` or `rotateImageFile90`
- **THEN** single-pass inverse transforms keep canvas pixels under 16,000,000 and `finally` blocks zero canvases and close `ImageBitmap`s

### Requirement: Portrait aspect-ratio fidelity, camera lifecycle recovery, and capture locking
The system SHALL preserve 1:1 pixel aspect ratios in portrait mobile viewfinders, match `slab` (`3:4`) and `note` (`16:9`/`2:1`) crop outputs to their reticles, recover from `track.onended`/`visibilitychange`, and guard captures with synchronous refs and timeouts.

#### Scenario: Mobile portrait viewfinder classifies coins and crops slabs accurately
- **WHEN** a mobile user scans a round coin or vertical slab in portrait orientation
- **THEN** `evaluateFrameMetrics` receives `containerAspect` with square sample pixels so coins are not misclassified as notes, and `slab` crops output portrait `3:4` framing

#### Scenario: Camera backgrounding, stream collision, and takePhoto hang recovery
- **WHEN** the PWA returns from background, `takePhoto()` stalls >2.5s, or inline and guided cameras are toggled
- **THEN** only one camera stream is active, `visibilitychange`/`track.onended` cleanly re-acquires or offers retry, and `takePhoto` falls back to burst capture without post-close `onComplete` firing
