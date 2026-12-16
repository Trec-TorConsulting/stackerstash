# Spec Delta

## ADDED Requirements

### Requirement: Graded slab dual extract never circular-masks the holder
When dual extract runs for a graded coin slab Obverse or Reverse upload, the system SHALL NOT store a circular cutout of the full plastic holder (label and body) as `OBVERSE` or `REVERSE`. A circular face cutout is allowed only when it isolates the enclosed coin rim inside the window.

#### Scenario: Large circle covering label is rejected as coin face
- **WHEN** circular detection returns a disk large enough to include the grading label and outer holder body
- **THEN** that disk is not stored as the `OBVERSE` or `REVERSE` coin cutout

#### Scenario: Holder silhouette kept when coin window fails
- **WHEN** a graded coin slab upload has a detectable rectangular holder but coin-in-window detection fails
- **THEN** the system still stores a rectangular full-holder companion (`SLAB_FRONT` or `SLAB_BACK`) and does not replace it with a round-masked holder

#### Scenario: Dual failure falls back to rectangular slab processing
- **WHEN** dual extract cannot safely produce a coin-only circle or a clean holder cutout for a graded coin slab
- **THEN** the upload path processes the face with rectangular slab cropping rather than coin circular masking

## MODIFIED Requirements

### Requirement: Four-image graded coin slab pipeline
When a graded coin slab (category `SLAB` or a non-paper, non-card grading service such as NGC/PCGS/ICG/ANACS/CACG) receives an Obverse or Reverse upload with background removal / clean cutout enabled, the system SHALL derive **two** stored photos from that single capture whenever both layers can be isolated safely: a circular coin-only cutout labeled `OBVERSE` or `REVERSE`, and a full-holder cutout with transparent background labeled `SLAB_FRONT` (from Obverse) or `SLAB_BACK` (from Reverse). Capturing Front and Back therefore yields up to four vault images. When only the holder layer can be isolated safely, the system SHALL store the rectangular holder companion and SHALL NOT store a circular porthole of that holder as the face photo. Paper banknote graders (`PMG`, `PCGS_BANKNOTE`) and trading-card graders SHALL NOT use this dual split.

#### Scenario: Front and Back graded slab intake yields four photos
- **WHEN** a user uploads Front and Back photos for an NGC/PCGS/ICG graded coin slab with clean cutout enabled
- **THEN** the item stores `OBVERSE` (front coin), `REVERSE` (back coin), `SLAB_FRONT` (full front holder), and `SLAB_BACK` (full back holder)

#### Scenario: Coin cutout is near-square; holder cutout stays portrait
- **WHEN** dual extraction succeeds on a tall grading holder containing a circular coin
- **THEN** the coin photo is a near-square transparent circular cutout and the companion slab photo remains taller than it is wide with the desk/mat removed

#### Scenario: PMG note slab does not dual-split
- **WHEN** a PMG or PCGS Banknote item receives an Obverse upload with clean cutout
- **THEN** the system stores a single note/holder cutout as `OBVERSE` and does not create `SLAB_FRONT` or a circular coin crop

#### Scenario: Awkward orientation still keeps rectangular holder
- **WHEN** a PCGS or NGC coin slab is photographed with the coin reading upright while the label is inverted, or with the reverse framed landscape so the label sits beside the coin
- **THEN** dual extract still produces a rectangular `SLAB_FRONT` or `SLAB_BACK` companion (and a coin face only if the enclosed rim is isolated), and the stored face photos are not circular portholes of the holder
