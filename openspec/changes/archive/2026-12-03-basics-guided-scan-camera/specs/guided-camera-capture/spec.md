# Spec Delta

## ADDED Requirements

### Requirement: Native Guided Scan basics capture loop
The **native mobile** Guided Scan screen SHALL present a live camera preview with a fixed circular coin reticle, torch toggle (when hardware supports it), zoom controls, and a manual shutter that drives the Front→Back capture sequence. The native capture camera SHALL NOT run soft-assist still sampling, Guided / Auto-Snap still sampling, on-green identify-during-preview, or live reticle shape morphing on the same `CameraView` session used for shutter capture.

#### Scenario: Manual shutter captures without competing stills
- **WHEN** a user taps the shutter on native Guided Scan
- **THEN** the client captures via a single `takePictureAsync` (or equivalent) without concurrent soft-assist or Guided still-analysis loops on that camera session

#### Scenario: Fixed coin reticle on native
- **WHEN** a user opens native Guided Scan
- **THEN** the dashed alignment guide is a centered circular coin reticle that does not morph to note/slab/card geometries during the preview session

#### Scenario: Intake receives coin shapeMode
- **WHEN** Front and Back captures complete on native Guided Scan
- **THEN** the client navigates to Intake Review with `shapeMode: coin` while still allowing the user to edit category on review

### Requirement: Fresh native Scan camera entry
The native app SHALL open a fresh Guided Scan Front (obverse) camera whenever the user selects the Scan tab or chooses “Scan Next” after a successful save from Intake Review, discarding any mid-flow reverse step or Intake Review screen left on the Scan stack.

#### Scenario: Scan tab always opens fresh Guided Scan
- **WHEN** a user presses the Scan tab while Intake Review or a reverse capture step is on the Scan stack
- **THEN** the Scan nested stack resets to Guided Scan at the Front step with a new session token

#### Scenario: Scan Next after save opens fresh Guided Scan
- **WHEN** a user saves an item from Intake Review and taps Scan Next
- **THEN** navigation resets to Guided Scan at the Front step rather than popping back to a prior reverse/review state

## MODIFIED Requirements

### Requirement: Live alignment reticle and zoom controls
The system (PWA and native mobile clients) SHALL provide a live camera viewfinder with alignment reticles and hardware zoom controls (1x, 2x, 3x presets and continuous zoom fallback). The **PWA** SHALL use category-adaptive reticles (circular for coins/rounds, 5:7 rounded rectangle for trading cards, vertical rectangle for slabs/bars, and wide rectangle for paper currency). The **native mobile** Guided Scan screen SHALL render a **fixed circular coin reticle** (no live auto-shape morphing and no user-facing Coin / Note / Slab / Card shape-mode switcher strip). Torch / step badge controls SHALL remain tappable without being covered by a mode strip.

#### Scenario: Opening guided camera for a coin
- **WHEN** a user selects "Take Photo" or "Guided Scan" for a coin
- **THEN** the live viewfinder opens with a centered circular reticle, zoom slider/presets, and torch toggle (when supported by device hardware)

#### Scenario: Native fixed coin reticle without mode pills
- **WHEN** a user opens native Guided Scan
- **THEN** the reticle remains circular for the session, no Coin / Note / Slab / Card shape-mode pills appear above the dashed reticle, and torch / step badge controls remain tappable

#### Scenario: User switches zoom level in viewfinder
- **WHEN** a user taps the 2x zoom button in the viewfinder
- **THEN** the camera viewfinder applies 2x zoom smoothly without shifting reticle center

#### Scenario: Category-adaptive shape hints sent to intake
- **WHEN** photos are captured under circular (coin), card/slab (rect), or currency (note) reticle geometries
- **THEN** the mobile client sends the specific `shape_hint` to the photo upload API with `remove_background=true` so server-side precision cutout activates automatically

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

### Requirement: Reliable Auto-Snap for shiny collectibles
On soft-assist / frame-stream capable guided cameras (notably the **PWA**), the system SHALL treat Guided / Auto-Snap as a **subject-aware lock**, not a wall-clock countdown. Lock progress SHALL advance only while a collectible is detected, shape-compatible with the current reticle geometry, sufficiently centered, acceptably sharp, free of severe motion between evaluation ticks, and not blocked by severe underexposure or subject-obscuring glare. The **current native Expo CameraView Guided Scan** SHALL NOT enable Guided / Auto-Snap still sampling on the capture camera; manual shutter is the sole capture trigger.

#### Scenario: Steady locked item triggers Auto-Snap (PWA)
- **WHEN** Auto-Snap / Guided is enabled on a capable client and a collectible remains detected, shape-locked, centered, sharp, and steady across the lock window without severe glare
- **THEN** the camera automatically captures the frame without requiring a manual shutter press

#### Scenario: Timer alone does not fire shutter
- **WHEN** Auto-Snap / Guided is enabled but no collectible is detected or lock gates fail
- **THEN** the shutter does not fire solely because wall-clock time elapsed

#### Scenario: Native Expo CameraView has no Guided still autosnap
- **WHEN** a user opens native Guided Scan on Expo CameraView without a frame-processor pipeline
- **THEN** no Guided / Auto-Snap still-analysis loop runs on the capture camera and photos are taken only via manual shutter or library import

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

#### Scenario: Native Expo CameraView omits live subject overlay
- **WHEN** a user opens native Guided Scan on Expo CameraView without a frame-processor pipeline
- **THEN** no live subject bounding overlay is rendered from still-sample analysis on the capture camera

## REMOVED Requirements

### Requirement: Guided Auto-Snap perfection deferred
**Reason:** Superseded by native basics capture — soft-assist / on-green ID are no longer the native capture UX priorities; those contracts remain PWA-scoped under Soft-assist and On-green requirements above.
