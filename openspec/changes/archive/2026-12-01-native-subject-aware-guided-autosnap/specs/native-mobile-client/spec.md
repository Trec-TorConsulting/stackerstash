## MODIFIED Requirements

### Requirement: Native Camera Viewfinder with Real-Time Subject Detection
The mobile client SHALL provide a full-screen native camera viewfinder utilizing hardware camera streams to detect collectible items (coins, slabs, banknotes, goldbacks, and trading cards) in real time from a top-down perspective, display an adaptive geometric reticle **and a live subject overlay when a subject is found**, provide hardware zoom controls (1x, 2x, 3x presets and pinch-to-zoom), torch toggle, and show a thumbnail preview of the obverse capture during reverse capture.

#### Scenario: Viewfinder detects circular coin
- **WHEN** the user points the camera top-down at a round coin or medallion with Guided subject detection active
- **THEN** the native viewfinder identifies the circular contour, locks an animated green bounding ring to the coin, and displays live sharpness and centering guidance

#### Scenario: Viewfinder detects elongated banknote or goldback
- **WHEN** the user points the camera top-down at an elongated currency note or goldback
- **THEN** the native viewfinder adjusts the bounding reticle to match the item's elongated aspect ratio and guides user alignment

#### Scenario: Viewfinder detects trading card rectangle
- **WHEN** the user points the camera top-down at a trading card in Card mode
- **THEN** the native viewfinder tracks a smoothed rounded-rectangle overlay to the outer card edges (not an inner text panel) and guides alignment into the 5:7 reticle

#### Scenario: User toggles camera hardware zoom preset
- **WHEN** the user taps the 2x or 3x zoom pill on the live viewfinder
- **THEN** the camera stream adjusts its optical/digital zoom factor immediately while maintaining reticle alignment

#### Scenario: Capturing reverse with obverse reference thumbnail
- **WHEN** the user completes the obverse capture and proceeds to the reverse step
- **THEN** the viewfinder renders a thumbnail preview of the captured obverse photo in an unobtrusive corner pill

### Requirement: Auto-Shutter Capture with Native Haptic Feedback
The mobile client SHALL automatically trigger photo capture and fire a physical haptic pulse when Guided is enabled and the detected collectible remains stable, centered, shape-compatible, and sharply focused within the reticle for the lock window (**subject-gated**, not a blind timer). The lock window target remains on the order of a few hundred milliseconds of sustained good frames once gates pass (approximately 300ms of continuous lock-ready samples), not multi-second countdowns while ignoring the scene.

#### Scenario: Steady subject triggers auto-snap
- **WHEN** Guided is enabled and the collectible is positioned steadily within the target framing without motion blur for the lock-ready window
- **THEN** the camera executes a high-resolution still capture, plays a native haptic success tap, and proceeds through the guided front/back flow

#### Scenario: Empty frame does not auto-snap on elapsed time
- **WHEN** Guided is enabled over an empty or invalid scene long enough that a timer-only implementation would have fired
- **THEN** no automatic capture occurs

#### Scenario: Manual shutter override
- **WHEN** the user taps the manual capture button
- **THEN** the camera immediately captures a high-resolution frame regardless of auto-snap readiness
