# Spec Delta

## MODIFIED Requirements

### Requirement: Clean-room schematic die-marker overlays
The system SHALL render clean-room schematic SVG die-marker zone overlays (normalized obverse/reverse coordinates, clock-face cues, and concise original diagnostic prompts) alongside an interactive zoom loupe on the user's captured photo whenever a scanned or viewed item matches a known variety or error.

#### Scenario: User views die-marker overlay for a known variety date
- **WHEN** a user scans or opens a `1955` Lincoln Cent, `1937-D` Buffalo Nickel, or `1942/41` Mercury Dime matching a variety entry
- **THEN** the Web PWA and Native Mobile UI display a schematic SVG overlay highlighting the relevant obverse or reverse zone with a clock-face cue and diagnostic prompt next to a zoomable view of the user's photo, without bundling copyrighted reference photographs

#### Scenario: Overlay bundle remains offline and compact
- **WHEN** schematic overlay definitions are loaded offline on Web or Mobile
- **THEN** overlays for the core set ship within the core offline budget, further overlays arrive in optional packs, and installed overlays render with zero network requests
