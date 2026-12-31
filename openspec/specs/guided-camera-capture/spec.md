# guided-camera-capture Specification

## Purpose
Provides a CoinSnap-style live camera viewfinder with alignment reticles, zoom controls, real-time framing/sharpness/lighting guidance, and a guided Front-to-Back capture sequence.

## Requirements

### Requirement: Live alignment reticle and zoom controls
The system (Web PWA, iOS Native, and Android Native) SHALL provide a zero-friction live camera viewfinder that opens by default in **Auto-Detect** mode with **Auto-Snap ON** and hardware/digital zoom controls (`1x`, `1.5x`, `2x`, `3x`). All platforms SHALL use tracking corner brackets that follow the detected subject (circle, card, slab, bar, or note) with a centered fallback search guide when no subject is detected, SHALL NOT force a locked circular coin reticle on open, and SHALL capture the full unclipped sensor frame (typically `4:3`) rather than pre-cropping to `1:1`, `3:4`, or `16:9` inside the client. Auto-zoom SHALL smoothly ease a too-small subject toward `2x` where supported by the device camera, and users MAY optionally override reticle mode or zoom manually. Torch and step controls SHALL remain tappable when supported by hardware.

#### Scenario: Opening guided camera for a coin
- **WHEN** a user selects "Take Photo" or "Guided Scan" for a coin
- **THEN** the live viewfinder opens in Auto-Detect mode with tracking brackets, zoom slider/presets, and torch toggle (when supported by device hardware)

#### Scenario: Native tracking reticle without mode pills
- **WHEN** a user opens native Scan Capture with no subject
- **THEN** framing shows centered corner brackets (no dashed ring), no Coin / Note / Slab / Card shape-mode pills appear, and torch / step badge controls remain tappable

#### Scenario: Native brackets follow the subject
- **WHEN** the frame stream detects a collectible while the user holds the phone still
- **THEN** the corner brackets move to the detected subject (tracking guide) instead of requiring the user to walk the phone until the item sits in a fixed center box

#### Scenario: Too-small card or note auto-zooms
- **WHEN** native Scan Capture sees a centered or mildly off-center card or note that fills too little of the frame
- **THEN** the camera eases toward 2x on its own so the user does not need to move closer

#### Scenario: Opening guided camera defaults to Auto-Detect and Auto-Snap ON across platforms
- **WHEN** a user opens Guided Scan on Web PWA, iOS Native, or Android Native
- **THEN** the viewfinder starts in Auto-Detect mode with Auto-Snap enabled, shows tracking corner brackets without forcing a circular coin lock, and leaves torch, zoom, and manual shutter controls accessible

#### Scenario: Full-frame capture preserves subject borders
- **WHEN** a user captures a coin, slab, bar, card, or note in Guided Scan on Web PWA, iOS Native, or Android Native
- **THEN** the client captures the full unclipped camera frame without browser-side `1:1`, `3:4`, or `16:9` hard-cropping so backend isolation receives the complete subject border

#### Scenario: User switches zoom level in viewfinder
- **WHEN** a user taps the 2x zoom button in the viewfinder
- **THEN** the camera viewfinder applies 2x zoom smoothly without shifting reticle center, and automatic zoom stays off for the rest of that side (Front or Back)

#### Scenario: Native back capture starts at 1x
- **WHEN** native Scan Capture finishes the front photo and advances to the back
- **THEN** optical zoom resets to 1x, a manual zoom pin from the front does not carry over, and auto-zoom may step in again on the back the same way it does on the front

#### Scenario: Back capture resets zoom to 1x
- **WHEN** Guided Scan completes the front photo and advances to the back
- **THEN** zoom resets to `1x`, any manual zoom pin from the front is cleared, and auto-zoom may step in again on the back

#### Scenario: Native green lock on the back takes the photo
- **WHEN** Auto-Snap is on and the back guide completes lock after the post-front flip pause
- **THEN** the app takes the still without another focus-lock wait, without requiring the live shape label to rematch the front, and without holding the shutter for a same-side compare longer than a short bound (the compare fails open)

#### Scenario: Camera zooms in for a small or soft coin
- **WHEN** native Scan Capture sees a centered near-square (coin-like) item that is too small, or still soft while it does not fill the frame
- **THEN** the camera eases from 1x toward 2x on its own, highlights that zoom pill, and does not require the user to tap 2x

#### Scenario: Soft notes and cards do not soft-zoom
- **WHEN** native Scan Capture sees a centered wide note or tall card that is soft but not too small and not clipped
- **THEN** the camera holds the current optical zoom (soft-only zoom is coin-shaped only) so 1x↔2x does not clip the long edge

#### Scenario: Camera zooms back out when the item no longer fits
- **WHEN** automatic zoom is active and the detected item is cut off by the frame
- **THEN** the camera eases back toward 1x so the whole item stays inside the brackets

#### Scenario: A close soft item does not zoom out
- **WHEN** a centered item already fills the brackets and the face is still soft
- **THEN** the camera holds its zoom, does not capture, and tells the user to move back

#### Scenario: Category-adaptive shape hints sent to intake
- **WHEN** photos are captured under circular (coin), card/slab (rect/slab), bar (bar), or currency (note) geometries
- **THEN** the client sends the specific `shape_hint` to the photo upload API with `remove_background=true` and `clean_cutout=true` so server-side precision cutout activates automatically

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
The guided camera viewfinder SHALL evaluate frames on-device and display a live smoothed subject overlay aligned to the rendered camera viewport, adapting geometry to the detected subject shape (circle, card, slab, note). Native Scan Capture SHALL drive that overlay from the camera frame stream and SHALL NOT drive it by polling still captures on the shutter camera.

#### Scenario: Subject detected in viewfinder (PWA)
- **WHEN** the live camera preview detects a collectible item inside the frame
- **THEN** the viewfinder renders a bounding overlay positioned over the detected subject and updates its visual state when framing is locked

#### Scenario: Coin tracking closes in on centered coin (PWA)
- **WHEN** a circular coin is centered in the camera frame with uneven background shadows or holding fingers along the margin
- **THEN** the live subject bounding box centers over the coin and closes in around its rim rather than drifting or sticking to the frame's right margin

#### Scenario: No subject detected (PWA)
- **WHEN** the live camera preview detects no foreground subject
- **THEN** no live subject overlay is rendered and the advisory pill prompts the user to place an item in frame

#### Scenario: Shape mismatch without mode-switch prompt
- **WHEN** a detected subject’s aspect conflicts with the current auto-derived geometry
- **THEN** the UI prompts the user to reframe the item (not to switch a shape mode), and Guided lock continues once the detected geometry is compatible

#### Scenario: Native Expo CameraView omits live subject overlay
- **WHEN** a user opens native Scan Capture and a subject is detected in the frame stream
- **THEN** a subject overlay is rendered from that stream and no still-sample loop runs on the capture camera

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
On Web PWA, iOS Native, and Android Native guided cameras, Auto-Snap SHALL use the shared subject-aware `guidedLock` state machine rather than a blind timer or short tick counter. Lock progress SHALL advance only while a subject is detected, shape-compatible, centered within `0.28` normalized radius of frame center (`cx/cy` within `0.24..0.76`, edge cutoff margin `0.03`, centered inset `0.34..0.66`), sharp inside the subject's inset core (`coreEdge`, preventing textured desk mats from masking blurry coins), free of fingers/hands reaching into the frame (`handInFrame`), steady across consecutive frames, and free of severe underexposure or localized specular glare. After the front photo, Auto-Snap SHALL wait **4.0 seconds** before arming the back step, lock the front shape across the flip, and require full lock completion on the back before firing. Auto-Snap SHALL be ON by default and toggleable off without disabling the manual shutter.

#### Scenario: Steady locked item triggers Auto-Snap (PWA)
- **WHEN** Auto-Snap is enabled and a collectible remains detected, shape-locked, centered, sharp, and steady across the lock window without severe glare
- **THEN** the camera automatically captures the frame without requiring a manual shutter press

#### Scenario: Timer alone does not fire shutter
- **WHEN** Auto-Snap is enabled but no collectible is detected or lock gates fail
- **THEN** the shutter does not fire solely because wall-clock time elapsed

#### Scenario: Single-tick metric flicker during lock
- **WHEN** Auto-Snap lock progress is advancing and a single evaluation tick briefly drops steadiness or sharpness
- **THEN** lock progress pauses or steps back gracefully rather than immediately resetting to zero

#### Scenario: Subject motion resets lock
- **WHEN** the detected subject moves substantially between evaluation ticks or leaves the frame while Auto-Snap is enabled
- **THEN** lock progress decays or resets and auto-capture is withheld until the subject is re-acquired and steadied

#### Scenario: Off-center corner subject or textured mat glare never fires Auto-Snap
- **WHEN** a collectible sits in a frame corner or a blurry coin rests on a high-contrast carbon-fiber desk mat on Web PWA, iOS, or Android
- **THEN** Auto-Snap withholds capture, keeps the guide amber, and displays actionable guidance ("Center the item in the frame" or "Hold steady — sharpening")

#### Scenario: Back capture enforces 4-second flip window and full lock completion
- **WHEN** Auto-Snap captures the Front photo on Web PWA, iOS Native, or Android Native
- **THEN** Auto-Snap waits 4.0 seconds before arming the Back step, preserves the front shape lock during the flip, and waits for full lock completion before auto-capturing the Back photo

#### Scenario: Native Expo CameraView has no Guided still autosnap
- **WHEN** a user opens native Scan Capture
- **THEN** Auto-Snap is driven by the frame stream and no still-sample loop fires the shutter

#### Scenario: Native auto-snap can be turned off
- **WHEN** a user turns Auto-Snap off on native Scan Capture
- **THEN** no automatic capture occurs and the manual shutter still captures

#### Scenario: Native back photo waits for the flip
- **WHEN** native Auto-Snap captures the front photo
- **THEN** Auto-Snap waits about four seconds, ignores the turning item and any hand in the frame, and only captures the back after the same kind of subject has been held steady

#### Scenario: Fingers in the frame block the shutter
- **WHEN** a hand or fingers reach into the frame while the item is centered
- **THEN** Auto-Snap does not capture, and the guide tells the user to move their fingers out of the frame

#### Scenario: Back photo must differ from the front
- **WHEN** the back photo matches the front photo
- **THEN** the client stays on the back step, tells the user to flip the item, and does not open Review with two copies of the same side

### Requirement: Native hardware-assisted Guided lock
On native iOS (and Android when equivalent APIs exist), Guided mode SHALL bias continuous autofocus and exposure toward the detected subject region when available, and MAY momentarily lock AF/AE while lock progress is high, without preventing the user from cancelling Guided or using the manual shutter.

#### Scenario: Focus tracks detected subject
- **WHEN** Guided is enabled and a subject bounding region is available
- **THEN** the camera focus/exposure interest point tracks toward that region so the still capture is sharp on the collectible rather than the desk background

#### Scenario: Manual shutter always available
- **WHEN** Guided lock is incomplete or disabled
- **THEN** tapping the manual shutter still captures immediately

### Requirement: Capture-time glare and clipped-edge warnings
The guided camera and intake staging flow on both PWA and native mobile SHALL evaluate captured or staged frames for localized specular glare over the subject and clipped subject edges, surfacing a clear non-blocking warning and retake prompt when detected.

#### Scenario: Heavy glare detected on a captured or staged photo
- **WHEN** a user captures or stages a photo with severe specular glare obscuring the coin, capsule, or slab surface on PWA or native Scan Review
- **THEN** the UI displays a glare warning badge/banner on the staged photo recommending a retake with angled lighting, while still allowing the user to proceed if desired

#### Scenario: Clipped subject detected on a captured or staged photo
- **WHEN** auto-crop analysis detects that the subject is clipped against the frame border
- **THEN** the UI keeps the original frame uncropped and displays a concise framing hint ("Subject near edge — reframe for full border") so the user can retake before saving

### Requirement: Mobile-optimized client upload encoding and dimension cap
The client capture, auto-crop, and upload normalization pipeline SHALL cap output dimensions at `2048` pixels on the longest edge without upscaling smaller photos and encode uploads at `0.83–0.92` quality (using `image/webp` when supported by the browser canvas, with `image/jpeg` fallback).

#### Scenario: Guided camera capture produces compact upload
- **WHEN** the guided camera captures a frame on PWA or native mobile
- **THEN** the resulting upload file is bounded to at most `2048` pixels on its longest edge without upscaling and encoded within the configured quality range

#### Scenario: Client auto-crop respects mobile dimension and quality bounds
- **WHEN** client-side auto-crop crops a high-resolution photo from the camera or file picker
- **THEN** the cropped output is capped at `2048` pixels on its longest edge and encoded within the configured quality range

#### Scenario: Upload normalization compresses medium-sized picker photos
- **WHEN** a user selects a JPEG, PNG, or WebP photo larger than `350,000` bytes
- **THEN** the client normalizes and compresses it to at most `2048` pixels before upload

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
On PWA viewfinders and on native Scan Capture, the system SHALL evaluate subject presence, centering, sharpness, and lighting and signal soft-assist readiness with a green guide and haptic pulse when gates pass, while leaving the shutter under manual user control. Soft-assist SHALL NOT require Auto-Snap to be enabled. Native soft-assist SHALL use the frame stream and SHALL NOT poll still captures.

#### Scenario: Green and haptic on good framing (PWA)
- **WHEN** a collectible is detected, centered, acceptably sharp, and adequately lit
- **THEN** the guide transitions to green and the client fires a single haptic pulse (when hardware supports haptics) without requiring a photo to be taken

#### Scenario: Native note and card green at 1x without soft zoom
- **WHEN** a well-framed note or card is held steady at 1x with mild softness that would fail the coin sharpness floor
- **THEN** Guided lock still reaches green using shape-aware sharpness floors (note/card lower than coin) without requiring soft-only optical zoom

#### Scenario: Autofocus and auto-exposure track the subject
- **WHEN** native Scan Capture has a framed subject overlay that is not clipped
- **THEN** the client points AF/AE metering at the subject center (throttled) and a metering failure does not block the shutter

#### Scenario: Manual shutter always available
- **WHEN** soft-assist is green or not green
- **THEN** the user can still press the shutter to capture immediately

#### Scenario: Soft-assist without Guided toggle
- **WHEN** Auto-Snap is off
- **THEN** soft-assist green and haptic still operate from the same readiness gates and the shutter does not fire by itself

#### Scenario: PWA still-frame sampling
- **WHEN** the PWA cannot sustain continuous video analysis at native quality
- **THEN** the PWA SHALL sample still frames often enough to drive soft-assist with the same green/haptic contracts, documenting any cadence difference as a camera limitation only

#### Scenario: Native Expo CameraView skips soft-assist still loops
- **WHEN** a user opens native Scan Capture
- **THEN** soft-assist is driven by the frame stream, no still-sample loop runs, and no dashed lock ring is shown

### Requirement: On-green identification trigger
When soft-assist readiness has been sustained for a short steady window on the PWA, the client SHALL capture a downscaled still and invoke Vision identification for piece-level candidates, display a non-blocking candidate chip in the viewfinder, and MUST NOT block or replace the manual shutter. Native Scan Capture SHALL NOT run on-green identify during preview; identification stays on Scan Review.

#### Scenario: Steady green triggers identify (PWA)
- **WHEN** soft-assist remains green for the configured steady window on the PWA
- **THEN** the client sends a downscaled still to identify and shows the top candidate label when confidence warrants

#### Scenario: Identify failure does not block capture
- **WHEN** on-green identify fails or returns low confidence
- **THEN** the viewfinder remains usable and the shutter continues to work

#### Scenario: Native Expo CameraView skips on-green identify
- **WHEN** a user frames an item on native Scan Capture
- **THEN** the client does not capture preview stills for identify-during-preview and identification remains a Scan Review concern

### Requirement: Native Guided Scan basics capture loop
The native mobile Scan Capture screen SHALL present a live camera preview with corner-bracket framing (no dashed ring), torch toggle (when hardware supports it), zoom controls, a manual shutter, and a frame-stream subject analyzer for the Front→Back sequence. The capture camera SHALL NOT poll stills for analysis and SHALL NOT run on-green identify during preview. The detected geometric shape SHALL be passed to Scan Review.

#### Scenario: Manual shutter captures without competing stills
- **WHEN** a user taps the shutter on native Scan Capture
- **THEN** the client captures a single high-resolution still without a concurrent still-analysis loop

#### Scenario: Capture package isolation from assist helpers
- **WHEN** the Capture screen is loaded
- **THEN** it may subscribe to the frame-stream analyzer and Guided lock, and it does not poll the shutter for preview frames

#### Scenario: Intake receives coin shapeMode
- **WHEN** Front and Back captures complete on native Scan Capture after a note, card, or slab was detected
- **THEN** the client navigates to Scan Review with that `shapeMode` while still allowing the user to edit category on review

#### Scenario: No detection stays coin
- **WHEN** Front and Back captures complete with no detected subject
- **THEN** Scan Review receives `shapeMode: coin`

### Requirement: Native Scan Capture uses corner-bracket framing only
The native mobile Capture screen SHALL frame the subject with four soft L-shaped corner brackets. It SHALL NOT render a dashed circular or rectangular border ring or a live pulse animation on a lock ring. A subject overlay from the frame stream MAY be drawn in addition to the brackets.

#### Scenario: Corner brackets without dashed ring
- **WHEN** a user opens native Scan Capture
- **THEN** the viewfinder shows corner brackets and no dashed circular reticle border

#### Scenario: Subject overlay is not a dashed ring
- **WHEN** a subject is detected
- **THEN** the overlay follows the subject and the corner brackets remain visible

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

### Requirement: Specular hotspot glare gating before Auto-Snap
The guided camera on both PWA and native mobile SHALL evaluate contiguous specular highlight clusters inside the detected subject and SHALL withhold Auto-Snap while displaying directional glare guidance whenever localized glare exceeds safe bounds, without blocking the manual shutter.

#### Scenario: Localized specular hotspot on coin or slab blocks Auto-Snap
- **WHEN** a coin capsule or graded slab reflects a direct overhead light creating a contiguous clipped hotspot over the subject face
- **THEN** Auto-Snap withholds capture, the guide stays amber, and the viewfinder displays directional guidance recommending a slight tilt to reduce glare

#### Scenario: Distributed metallic luster does not false-trigger glare block
- **WHEN** a silver or gold coin exhibits bright distributed metallic highlights without a contiguous clipped hotspot obscuring the face
- **THEN** the glare gate passes and Auto-Snap proceeds normally once centering, sharpness, and steadiness pass

#### Scenario: Manual shutter overrides glare gate
- **WHEN** the glare gate is active on a reflective item and the user taps the manual shutter
- **THEN** the camera captures immediately and passes the image to review with post-capture glare evaluation

### Requirement: Smart low-light torch prompting, auto-torch assist, and selectable flash mode
The guided camera SHALL detect dim scenes using calibrated subject luminance with hysteresis, prominently prompt the user to enable the torch, support an optional Auto-Torch assist that prefers continuous torch over strobe flash and backs off if torch induces glare, and allow selectable still flash mode (`Off` default, `Auto`, `On`) on native clients.

#### Scenario: Dim scene highlights torch action
- **WHEN** subject luminance remains below the dim-light threshold across consecutive evaluation frames with torch off
- **THEN** the viewfinder displays an actionable low-light prompt and visually emphasizes the torch control until lighting improves or the user toggles torch

#### Scenario: Auto-Torch backs off when torch creates glare
- **WHEN** Auto-Torch turns on the continuous LED in a dim scene and the reflective subject immediately develops a severe specular hotspot
- **THEN** Auto-Torch turns the torch back off for that capture step and prompts the user to angle the item toward ambient light instead of oscillating

#### Scenario: Native still flash defaults to Off and is user-selectable
- **WHEN** a user opens native Scan Capture
- **THEN** still flash mode defaults to `Off` to prevent coin/slab glare, and the user may cycle flash mode to `Auto` or `On` for matte paper notes or cards

### Requirement: Web same-side duplicate capture protection
The PWA guided camera SHALL compare the captured Back (Reverse) image against the staged Front (Obverse) image within a bounded timeout and SHALL keep the user on the Back step with a flip prompt if both captures appear to show the same side, failing open if comparison times out.

#### Scenario: Duplicate front capture detected on Web Back step
- **WHEN** a user captures the Back photo in the PWA guided camera without flipping the item
- **THEN** the modal stays on the Back step, prompts the user to flip the item, and does not advance to review with two identical faces

#### Scenario: Slow comparison fails open on Web Back step
- **WHEN** the same-side comparison exceeds its timeout bound on a constrained device
- **THEN** the PWA accepts the Back capture and advances to review without blocking intake

### Requirement: On-device edge subject segmentation with chroma-aware geometric fallback
The guided camera SHALL support an on-device edge segmentation provider on native mobile and PWA to isolate foreground collectibles on busy, low-contrast, or reflective surfaces, and SHALL seamlessly fall back to a chroma-aware geometric detector whenever the edge model is unavailable, warming up, or exceeds its per-frame latency budget.

#### Scenario: Edge segmenter isolates collectible on busy surface
- **WHEN** a coin, slab, card, or note is placed on a patterned or low-contrast desk surface and on-device edge segmentation is available
- **THEN** the viewfinder derives the subject bounding box and shape classification from the segmentation mask within the frame latency budget

#### Scenario: Deterministic fallback when edge model is unavailable
- **WHEN** the device lacks hardware acceleration, is running in a simulator, or the edge segmenter exceeds its latency budget
- **THEN** the viewfinder transparently falls back to the chroma-aware geometric detector without interrupting live tracking or capture

### Requirement: Coin inside a square flip is the framed subject
On PWA and native guided scan, a coin or round centered in a near-square 2x2 flip SHALL be the live subject. The overlay and detected shape SHALL follow that piece, not the cardboard. A specular hotspot on the window SHALL NOT move the overlay onto the holder or block a coin-centered still from the shutter.

#### Scenario: Cent in a bright square flip
- **WHEN** the viewfinder sees a copper cent centered in a bright near-square 2x2 on a desk
- **THEN** the overlay bounds the coin, the detected shape is a coin, and the guide sits on the cent rather than the cardboard corners

#### Scenario: Mylar hotspot does not steal the frame
- **WHEN** a clipped reflection covers part of the flip window and the coin rim is still visible
- **THEN** the overlay stays on the coin and the manual shutter still returns a still of the cent

#### Scenario: Printed coin on a trading card stays a card
- **WHEN** the outer subject matches a trading-card aspect and only prints a coin
- **THEN** the overlay stays on the outer card

### Requirement: Server-only image processing on intake
Clients (Web PWA, iOS Native, and Android Native) SHALL display normalized full-frame previews during intake without running destructive client-side automatic cropping (`autoCrop.ts` or `harmonizeCropPair`). Uploads SHALL send `auto_crop=true`, `clean_cutout=true`, `remove_background=true`, and the resolved `shape_hint` so the backend produces the single authoritative vault image across all platforms. Clients SHALL send `auto_crop=false` and `clean_cutout=false` only when the user explicitly confirms a manual crop/rotate adjustment.

#### Scenario: Intake staging previews full frame and delegates cutout to backend
- **WHEN** a user captures or uploads item photos on Web PWA, iOS Native, or Android Native without manual crop edits
- **THEN** the staging UI displays the unclipped full-frame preview and uploads it to the backend with `auto_crop=true`, `clean_cutout=true`, `remove_background=true`, and `shape_hint`

#### Scenario: Manual crop adjustment overrides backend auto-crop
- **WHEN** a user opens the manual crop/rotate editor on a staged photo and confirms custom framing
- **THEN** the client displays the user-framed preview and uploads it with `auto_crop=false` and `clean_cutout=false`

### Requirement: Live slab barcode and QR detection across platforms
Guided Scan on Web PWA, iOS Native, and Android Native SHALL continuously inspect live frames for slab QR codes and linear barcodes (`qr`, `code-128`, `code-39`, `data-matrix`, `pdf-417`, `ean-13`, `upc-e`). Web PWA SHALL use the native `BarcodeDetector` API when available and lazily fall back to a lightweight JS decoder on Safari/WebKit without blocking the main thread. Detected codes SHALL resolve through `POST /api/v1/vision/parse-code` and pre-fill cert metadata on review.

#### Scenario: Chrome/Android/iOS detects slab barcode during capture
- **WHEN** a user holds a graded slab barcode or QR code in front of the Guided Scan camera
- **THEN** the client detects the code without blocking capture, resolves canonical cert fields via the backend parser, and pre-fills grading service and cert number on the review step

#### Scenario: Safari/WebKit uses lazy fallback decoder
- **WHEN** a user runs Web PWA Guided Scan on Safari or another browser without `BarcodeDetector`
- **THEN** a lightweight JS decoder scans downsampled analysis frames lazily and pre-fills cert metadata when a valid code is found

### Requirement: Zero-friction post-save Scan Next loop
After successfully saving a scanned item on Web PWA, iOS Native, or Android Native, the client SHALL offer an immediate one-tap **Save & Scan Next** (or **Scan Next**) action that clears staged state and returns directly to a fresh Front Guided Scan camera view.

#### Scenario: Collector scans multiple items sequentially on Web PWA
- **WHEN** a user clicks **Save & Scan Next** after reviewing a scanned item on `/scan`
- **THEN** the item saves, staged photos and form fields reset cleanly, and the live Guided Scan modal opens immediately at Step 1 (Front)

### Requirement: Overhead camera level assist (progressive enhancement)
On mobile/tablet devices with orientation sensors, Guided Scan SHALL display a subtle overhead level indicator (using native accelerometer on iOS/Android and `DeviceOrientationEvent` on mobile browsers). Desktop browsers or denied sensor permissions SHALL omit the indicator cleanly without blocking capture.

#### Scenario: Mobile device displays tilt guidance
- **WHEN** a user holds an iPhone, Android device, or tablet above a collectible
- **THEN** the viewfinder displays a subtle level bubble that highlights when held nearly parallel to the surface

#### Scenario: Desktop browser omits level indicator
- **WHEN** a user opens Web PWA Guided Scan on a desktop webcam without orientation sensors
- **THEN** no broken indicator or permission error appears and capture proceeds normally

### Requirement: Anchored target reticle with 3-state lock readiness on native iOS
On native mobile (`CaptureScreen`), the primary 4 corner-bracket target frame SHALL remain anchored at the center of the viewfinder with a subtle dimmed outer scrim so the user has a stable spatial reference for placement and distance. The anchored brackets SHALL visually progress through three clear states: **Searching** (neutral slate/white), **Aligning** (amber with a live lock-progress bar), and **Locked** (green + haptic).

#### Scenario: Anchored corner brackets stay centered while tracking subject
- **WHEN** the user opens Scan Capture on iOS and moves a coin or desk clutter in front of the lens
- **THEN** the primary 4 corner brackets remain anchored in the center target zone and do not jump erratically around the screen

#### Scenario: User sees lock progress before green capture
- **WHEN** the item is aligned inside the target zone and lock progress advances
- **THEN** the anchored brackets turn amber and display a smooth progress bar before turning green at lock

### Requirement: Hysteresis-gated smoothed overlay and debounced guidance
On native mobile (`CaptureScreen`), the live subject overlay SHALL use EMA-smoothed preview coordinates (`smoothedPreviewBox` and preserved `prevSubjectBox` across frames), SHALL apply presence hysteresis (requiring consecutive detections before appearing and holding briefly on single-frame dropouts) and shape-mode hysteresis (preventing rapid `coin` ↔ `card`/`slab` snapping), and SHALL animate position/size transitions smoothly. Guidance text updates SHALL be debounced (~700 ms minimum hold for non-terminal cues) except when transitioning immediately to **Locked** or an error state, and the camera level indicator SHALL be positioned without shifting the bottom guidance pill or zoom bar. Auto-zoom SHALL require a calm dwell (~6 frames / 600 ms) and SHALL pause once lock progress exceeds `0.25`.

#### Scenario: Single-frame detection dropout does not flash the overlay
- **WHEN** a subject is steadily tracked and a single frame fails detection
- **THEN** presence hysteresis retains the smoothed subject indicator briefly without flashing off and on

#### Scenario: Guidance text remains readable during live framing
- **WHEN** consecutive 10 Hz frames alternate between minor framing cues before lock
- **THEN** the guidance pill holds the current non-terminal message for at least 700 ms before updating

#### Scenario: Auto-zoom does not interrupt a near-lock
- **WHEN** `lock.progress > 0.25` during live framing
- **THEN** automatic zoom ramping is suppressed until the lock resets or capture completes

#### Scenario: Level indicator does not shift bottom controls
- **WHEN** the device is tilted or becomes level while scanning
- **THEN** the level indicator updates in place without vertically shifting the guidance pill or zoom control bar
