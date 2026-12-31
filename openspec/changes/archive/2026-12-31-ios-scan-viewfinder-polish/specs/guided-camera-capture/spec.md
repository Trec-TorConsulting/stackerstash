## ADDED Requirements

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
