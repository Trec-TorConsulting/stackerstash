## MODIFIED Requirements

### Requirement: Reliable Auto-Snap for shiny collectibles
The guided camera SHALL treat Guided / Auto-Snap as a **subject-aware lock**, not a wall-clock countdown. Lock progress SHALL advance only while a collectible is detected, shape-compatible with the active reticle mode, sufficiently centered within the reticle, acceptably sharp, free of severe motion between evaluation ticks, and not blocked by severe underexposure or subject-obscuring glare. Auto-Snap SHALL trigger capture when lock reaches completion under those gates, while still tolerating minor specular highlights and a brief single-tick flicker. Auto-Snap SHALL be available by default in auto mode on clients that already enable it by default, while the native Scan Guided control may remain an explicit opt-in toggle.

#### Scenario: Steady locked item triggers Auto-Snap
- **WHEN** Auto-Snap / Guided is enabled and a collectible remains detected, shape-locked, centered, sharp, and steady across the lock window without severe glare
- **THEN** the camera automatically captures the frame without requiring a manual shutter press

#### Scenario: Timer alone does not fire shutter
- **WHEN** Guided is enabled but no collectible is detected (empty desk, hand only, or subject far outside the reticle) for longer than the historical countdown duration
- **THEN** the camera MUST NOT auto-capture; lock progress stays near zero and guidance prompts the user to place or reframe the item

#### Scenario: Single-tick metric flicker during lock
- **WHEN** Auto-Snap lock progress is advancing and a single evaluation tick briefly drops steadiness or sharpness
- **THEN** lock progress pauses or steps back gracefully rather than immediately resetting to zero

#### Scenario: Subject motion resets lock
- **WHEN** the detected subject moves substantially between evaluation ticks or leaves the reticle while Guided is enabled
- **THEN** lock progress decays or resets and auto-capture is withheld until the subject is re-acquired and steadied

### Requirement: Live subject bounding-box feedback
The guided camera viewfinder (including the **native mobile** client) SHALL evaluate frames on-device and display a live smoothed subject overlay aligned to the rendered camera viewport without lateral displacement or margin drift, adapting geometry to the active shape mode (circle, card, slab/bar, note).

#### Scenario: Subject detected in viewfinder
- **WHEN** the live camera preview detects a collectible item inside the frame
- **THEN** the viewfinder renders a bounding overlay positioned over the detected subject matching the visible preview crop and updates its visual state when framing is locked

#### Scenario: Coin tracking closes in on centered coin
- **WHEN** a circular coin is centered in the camera frame with uneven background shadows or holding fingers along the margin
- **THEN** the live subject bounding box centers over the coin and closes in around its rim rather than drifting or sticking to the frame's right margin

#### Scenario: No subject detected
- **WHEN** the live camera preview detects no foreground subject
- **THEN** no live subject overlay is rendered and the advisory pill prompts the user to place an item in frame

#### Scenario: Shape mode mismatch guidance
- **WHEN** a detected subject’s aspect clearly conflicts with the selected reticle mode (e.g. round coin while Card mode is selected)
- **THEN** the UI hints to switch shape mode or reframe, and Guided lock does not complete until the subject is compatible or the user switches modes

## ADDED Requirements

### Requirement: Native hardware-assisted Guided lock
On native iOS (and Android when equivalent APIs exist), Guided mode SHALL bias continuous autofocus and exposure toward the detected subject region when available, and MAY momentarily lock AF/AE while lock progress is high, without preventing the user from cancelling Guided or using the manual shutter.

#### Scenario: Focus tracks detected subject
- **WHEN** Guided is enabled and a subject bounding region is available
- **THEN** the camera focus/exposure interest point tracks toward that region so the still capture is sharp on the collectible rather than the desk background

#### Scenario: Manual shutter always available
- **WHEN** Guided lock is incomplete or disabled
- **THEN** tapping the manual shutter still captures immediately
