# Spec Delta

## MODIFIED Requirements

### Requirement: Live alignment reticle and zoom controls
The system (PWA and native mobile clients) SHALL provide a live camera viewfinder with category-adaptive alignment reticles (circular for coins/rounds, 5:7 rounded rectangle for trading cards, vertical rectangle for slabs/bars, and wide rectangle for paper currency) and hardware zoom controls (1x, 2x, 3x presets and continuous zoom fallback). The **native mobile** Guided Scan screen SHALL NOT present a user-facing Coin / Note / Slab / Card shape-mode switcher strip above the dashed reticle; reticle geometry SHALL adapt from on-device subject detection (defaulting to circular coin geometry when no subject is detected).

#### Scenario: Opening guided camera for a coin
- **WHEN** a user selects "Take Photo" or "Guided Scan" for a coin
- **THEN** the live viewfinder opens with a centered circular reticle, zoom slider/presets, and torch toggle (when supported by device hardware)

#### Scenario: Auto-adapting trading card reticle without mode pills
- **WHEN** the native Guided Scan viewfinder detects a portrait card- or slab-like subject
- **THEN** the live viewfinder renders a vertical rounded-rectangle reticle with approximately 5:7 aspect ratio without requiring the user to tap a Card or Slab mode control

#### Scenario: User switches zoom level in viewfinder
- **WHEN** a user taps the 2x zoom button in the viewfinder
- **THEN** the camera viewfinder applies 2x zoom smoothly without shifting reticle center

#### Scenario: Category-adaptive shape hints sent to intake
- **WHEN** photos are captured under circular (coin), card/slab (rect), or currency (note) reticle geometries
- **THEN** the mobile client sends the specific `shape_hint` to the photo upload API with `remove_background=true` so server-side precision cutout activates automatically

#### Scenario: Native scan has no shape-mode pill strip
- **WHEN** a user opens native Guided Scan
- **THEN** no Coin / Note / Slab / Card shape-mode pills appear above the dashed reticle, and torch / step badge / Auto-Snap controls remain tappable without being covered by a mode strip

### Requirement: Live subject bounding-box feedback
The guided camera viewfinder (including the **native mobile** client) SHALL evaluate frames on-device and display a live smoothed subject overlay aligned to the rendered camera viewport without lateral displacement or margin drift, adapting geometry to the detected subject shape (circle, card, slab/bar, note) rather than a manually selected mode.

#### Scenario: Subject detected in viewfinder
- **WHEN** the live camera preview detects a collectible item inside the frame
- **THEN** the viewfinder renders a bounding overlay positioned over the detected subject matching the visible preview crop and updates its visual state when framing is locked

#### Scenario: Coin tracking closes in on centered coin
- **WHEN** a circular coin is centered in the camera frame with uneven background shadows or holding fingers along the margin
- **THEN** the live subject bounding box centers over the coin and closes in around its rim rather than drifting or sticking to the frame's right margin

#### Scenario: No subject detected
- **WHEN** the live camera preview detects no foreground subject
- **THEN** no live subject overlay is rendered and the advisory pill prompts the user to place an item in frame

#### Scenario: Shape mismatch without mode-switch prompt
- **WHEN** a detected subject’s aspect conflicts with the current auto-derived reticle geometry
- **THEN** the UI prompts the user to reframe the item (not to switch a shape mode), and Guided lock continues once the detected geometry and reticle are compatible

### Requirement: Reliable Auto-Snap for shiny collectibles
The guided camera SHALL treat Guided / Auto-Snap as a **subject-aware lock**, not a wall-clock countdown. Lock progress SHALL advance only while a collectible is detected, shape-compatible with the current auto-derived reticle geometry, sufficiently centered within the reticle, acceptably sharp, free of severe motion between evaluation ticks, and not blocked by severe underexposure or subject-obscuring glare. Auto-Snap SHALL trigger capture when lock reaches completion under those gates, while still tolerating minor specular highlights and a brief single-tick flicker. Auto-Snap SHALL be available by default in auto mode on clients that already enable it by default, while the native Scan Guided control may remain an explicit opt-in toggle. Changing auto-derived shape SHALL NOT remount the camera session or block the UI thread for a perceptible mode-switch lag.

#### Scenario: Steady locked item triggers Auto-Snap
- **WHEN** Auto-Snap / Guided is enabled and a collectible remains detected, shape-locked, centered, sharp, and steady across the lock window without severe glare
- **THEN** the camera automatically captures the frame without requiring a manual shutter press

#### Scenario: Timer alone does not fire shutter
- **WHEN** Auto-Snap / Guided is enabled but no collectible is detected or lock gates fail
- **THEN** the shutter does not fire solely because wall-clock time elapsed
