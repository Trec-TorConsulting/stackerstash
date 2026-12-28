## ADDED Requirements

### Requirement: Expanded Varieties Taxonomy and 150+ Die Marker Overlays
The corpus SHALL include at least 750 clean-room variety and error rows in `varieties_and_errors.csv` (leaving `year` blank for generic errors) and at least 150 SVG die marker overlays mirrored identically to frontend and mobile data bundles.

#### Scenario: Web and Mobile overlay bundles stay synchronized
- **WHEN** die marker overlays are expanded and compiled
- **THEN** `data/corpus/die_marker_overlays.json`, `frontend/src/data/dieMarkerOverlays.json`, and `mobile/src/data/dieMarkerOverlays.json` contain identical content with at least 150 entries
