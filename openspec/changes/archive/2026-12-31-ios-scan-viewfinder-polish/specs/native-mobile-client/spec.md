## ADDED Requirements

### Requirement: Enterprise-grade anchored viewfinder and consolidated bottom assist
The iOS `CaptureScreen` viewfinder SHALL anchor its corner-bracket target frame in the center with a dimmed outer scrim, render a 3-state lock readiness indicator (Searching, Aligning with progress bar, Locked green), animate any smoothed subject overlay with presence and shape hysteresis, debounce non-terminal guidance text, and keep the bottom zoom controls stationary without vertical layout shifts from tilt/level or cert badges.

#### Scenario: User knows when the item is in the right spot
- **WHEN** the user places an item inside the anchored center corner brackets on iOS
- **THEN** the viewfinder transitions from Searching (neutral) to Aligning (amber with visible lock progress bar) and then Locked (green + haptic) with a single steady guidance pill
