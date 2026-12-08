# Spec Delta

## MODIFIED Requirements

### Requirement: Native Camera Viewfinder with Real-Time Subject Detection
The mobile client SHALL provide a full-screen native camera viewfinder utilizing a hardware frame stream to detect collectible items (coins, slabs, banknotes, goldbacks, and trading cards) in real time from a top-down perspective, display corner-bracket guides and a live subject overlay when a subject is found, provide hardware zoom controls (1x, 2x, 3x presets), torch toggle, and show a thumbnail preview of the obverse capture during reverse capture. Detection SHALL use geometric shape classes (coin, note, slab, card) and SHALL NOT require a learned object detector. There SHALL be no user-facing shape-mode switcher.

#### Scenario: Viewfinder detects circular coin
- **WHEN** the user points the camera top-down at a round coin or medallion
- **THEN** the native viewfinder identifies the circular subject, draws a subject overlay, and displays live sharpness and centering guidance

#### Scenario: Viewfinder detects elongated banknote or goldback
- **WHEN** the user points the camera top-down at an elongated currency note or goldback
- **THEN** the native viewfinder classifies the subject as a note and guides alignment without a shape-mode switcher

#### Scenario: Viewfinder detects trading card rectangle
- **WHEN** the user points the camera top-down at a trading card
- **THEN** the native viewfinder tracks a smoothed rounded-rectangle overlay to the outer card edges (not an inner text panel)

#### Scenario: User toggles camera hardware zoom preset
- **WHEN** the user taps the 2x or 3x zoom pill on the live viewfinder
- **THEN** the camera stream adjusts its zoom factor immediately while maintaining guide alignment

#### Scenario: Capturing reverse with obverse reference thumbnail
- **WHEN** the user completes the obverse capture and proceeds to the reverse step
- **THEN** the viewfinder renders a thumbnail preview of the captured obverse photo in an unobtrusive corner pill

### Requirement: Auto-Shutter Capture with Native Haptic Feedback
The mobile client SHALL automatically trigger photo capture and fire a haptic pulse when Auto-Snap is enabled and the detected collectible remains stable, centered, shape-compatible, and sharply focused for the lock window (subject-gated, not a blind timer). The lock window target remains on the order of a few hundred milliseconds of sustained good frames once gates pass. Auto-Snap SHALL be on by default and SHALL be turnable off. The manual shutter SHALL remain available.

#### Scenario: Steady subject triggers auto-snap
- **WHEN** Auto-Snap is enabled and the collectible is positioned steadily within the target framing without motion blur for the lock-ready window
- **THEN** the camera executes a high-resolution still capture, plays a native haptic success tap, and proceeds through the guided front/back flow

#### Scenario: Empty frame does not auto-snap on elapsed time
- **WHEN** Auto-Snap is enabled over an empty or invalid scene long enough that a timer-only implementation would have fired
- **THEN** no automatic capture occurs

#### Scenario: Manual shutter override
- **WHEN** the user taps the manual capture button
- **THEN** the camera immediately captures a high-resolution frame regardless of auto-snap readiness

#### Scenario: Auto-snap disabled
- **WHEN** the user turns Auto-Snap off
- **THEN** the shutter does not fire by itself and soft-assist guidance can still turn the guide green

### Requirement: Native soft-assist parity with PWA contracts
The PWA guided camera SHALL keep soft-assist readiness contracts (green guide, haptic on ready, on-green identify). Native Scan Capture SHALL implement soft-assist from the frame stream (green guide and haptic on ready) and SHALL NOT implement it by polling stills. Native Scan Capture SHALL NOT run on-green identify during preview. The manual shutter and library import SHALL remain available.

#### Scenario: Native Capture skips soft-assist still loops
- **WHEN** a user opens native Scan Capture and frames a steady, sharp subject
- **THEN** the guide turns green and a haptic fires without a still-sample loop and without a dashed lock ring

#### Scenario: Manual capture remains primary
- **WHEN** the user is on native Scan Capture
- **THEN** capture remains fully operable via manual shutter and library import

#### Scenario: Native does not identify during preview
- **WHEN** soft-assist is green on native Scan Capture
- **THEN** the client does not send a preview still to Vision identify
