# Spec Delta

## MODIFIED Requirements

### Requirement: Live alignment reticle and zoom controls
The system (PWA and native mobile clients) SHALL provide a live camera viewfinder with alignment reticles and hardware zoom controls (1x, 2x, 3x presets and continuous zoom fallback). The **PWA** SHALL use category-adaptive reticles (circular for coins/rounds, 5:7 rounded rectangle for trading cards, vertical rectangle for slabs/bars, and wide rectangle for paper currency). The **native mobile** Scan Capture screen SHALL use corner brackets that track the detected subject when one is present (CoinSnap-style hold-still framing), fall back to a centered search guide when none is detected, and SHALL NOT show a Coin / Note / Slab / Card shape-mode switcher. When the frame stream detects a subject, the native overlay SHALL follow that subject's geometry (circle, card, slab, or note), and auto-zoom SHALL enlarge a too-small subject of any shape so the user is not required to walk the phone closer. Torch and step controls SHALL remain tappable.

#### Scenario: Opening guided camera for a coin
- **WHEN** a user selects "Take Photo" or "Guided Scan" for a coin
- **THEN** the live viewfinder opens with a centered circular reticle, zoom slider/presets, and torch toggle (when supported by device hardware)

#### Scenario: Native tracking reticle without mode pills
- **WHEN** a user opens native Scan Capture with no subject
- **THEN** framing shows centered corner brackets (no dashed ring), no Coin / Note / Slab / Card shape-mode pills appear, and torch / step badge controls remain tappable

#### Scenario: Native brackets follow the subject
- **WHEN** the frame stream detects a collectible while the user holds the phone still
- **THEN** the corner brackets move to the detected subject (tracking guide) instead of requiring the user to walk the phone until the item sits in a fixed center box

#### Scenario: Too-small card or note auto-zooms
- **WHEN** native Scan Capture sees a centered or mildly off-center card or note that fills too little of the frame
- **THEN** the camera eases toward 2x on its own so the user does not need to move closer

#### Scenario: User switches zoom level in viewfinder
- **WHEN** a user taps the 2x zoom button in the viewfinder
- **THEN** the camera viewfinder applies 2x zoom smoothly without shifting reticle center, and automatic zoom stays off for the rest of that scan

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
- **WHEN** photos are captured under circular (coin), card/slab (rect), or currency (note) geometries
- **THEN** the mobile client sends the specific `shape_hint` to the photo upload API with `remove_background=true` so server-side precision cutout activates automatically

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

### Requirement: Reliable Auto-Snap for shiny collectibles
On guided cameras with a frame stream, including native Scan Capture, the system SHALL treat Auto-Snap as a subject-aware lock, not a wall-clock countdown. Lock progress SHALL advance only while a collectible is detected, shape-compatible, sufficiently centered, acceptably sharp, free of severe motion, and not blocked by severe underexposure or subject-obscuring glare. Auto-Snap SHALL trigger capture when lock reaches completion under those gates. Native Auto-Snap SHALL be on by default and SHALL be turnable off without disabling the manual shutter. Native Auto-Snap SHALL pause briefly after the front photo before arming the back photo.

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
