# Spec Delta

## ADDED Requirements

### Requirement: Non-destructive PWA intake and server-delegated edge extraction
The PWA camera intake SHALL stage and display photos non-destructively without applying irreversible or clipped client-side canvas crops, delegating precision edge-detection, circular/rectangular contour extraction, and tilt deskewing to the server-authoritative OpenCV processing pipeline (`auto_crop=true`), while offering an optional interactive manual crop adjustment tool during staging review.

#### Scenario: PWA camera capture of coin or slab
- **WHEN** a user captures a coin or graded slab in the PWA camera viewfinder
- **THEN** the staged photo preserves the full capture resolution and frame boundary without clipping edges, queues the photo with server auto-crop enabled, and displays an unclipped staging preview

#### Scenario: Optional manual crop adjustment in PWA staging
- **WHEN** a user taps "Adjust Crop" on a staged photo in the PWA review step
- **THEN** the interface renders an interactive rectangular crop overlay allowing the user to reposition and resize the crop boundary before submission
