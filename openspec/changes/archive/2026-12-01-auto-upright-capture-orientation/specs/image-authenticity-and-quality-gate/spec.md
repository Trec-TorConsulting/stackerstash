## MODIFIED Requirements

### Requirement: Automatic background removal and detail enhancement
The system SHALL process every newly captured or uploaded item image through EXIF normalization, automatic deskew (for tilted rectangular subjects), consistent padded subject cropping (~5–8% breathing room around the detected subject perimeter), **content-upright orientation** (0/90/180/270° when cues are confident), and detail enhancement before persistence, while preserving `object-contain` display in collection grid cards so subjects are never clipped by the UI.

#### Scenario: Processing a coin photo on neutral surface
- **WHEN** a user captures or uploads a coin photo
- **THEN** the server removes the surrounding background, crops tightly with 5–8% padding around the coin perimeter, orients the coin upright, and stores the cleaned image

#### Scenario: Processing a coin or slab photo on a textured or dark mat
- **WHEN** a user captures or uploads a photo of a coin, round, slab, note, or bar on a patterned (e.g., carbon-fiber) or dark mat
- **THEN** both client-side auto-crop and server-side processing isolate the foreground collectible without latching onto background mat texture, crop with 5–8% padding around the subject so rims/borders do not touch the frame edge, and store the cleaned image

#### Scenario: Processing a slightly tilted rectangular slab, note, or proof set
- **WHEN** a user captures or uploads a rectangular collectible (slab, note, proof set, or 2x2 flip) tilted by a small angle (e.g., 1°–15°)
- **THEN** the processing pipeline detects the dominant rectangle orientation, deskews the image upright before cropping, and stores a squared-up result without clipping corners

#### Scenario: Sideways reverse coin is corrected during processing
- **WHEN** a user captures a coin Reverse (e.g. Lincoln Shield cent) rotated so denomination text is not horizontal
- **THEN** post-crop processing rotates the subject so denomination/primary legend reads upright in the stored asset
