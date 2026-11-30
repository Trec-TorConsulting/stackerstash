# Spec Delta: guided-camera-capture

## ADDED Requirements

### Requirement: Reticle ROI Framing and Background-Free Cutout Mode
The guided camera capture system SHALL bound the capture region using the active viewfinder reticle Region of Interest (ROI) and support background-free cutout extraction so that captured collectible images eliminate distracting tabletop surfaces, reflections, and shadow fringes.

#### Scenario: Mobile camera captures coin inside circular reticle
- **WHEN** the mobile client captures a coin aligned within the circular reticle
- **THEN** the client passes the category shape hint (`coin`) and `remove_background=true` to the ingestion endpoint, producing an anti-aliased circular cutout with transparent background.

#### Scenario: Mobile camera captures slab or note inside rectangular reticle
- **WHEN** the mobile client captures a graded slab, paper banknote, or trading card within the rectangular reticle
- **THEN** the client passes the corresponding shape hint (`rect` or `note`) and `remove_background=true`, producing a clean rectangular crop devoid of table surfaces.
