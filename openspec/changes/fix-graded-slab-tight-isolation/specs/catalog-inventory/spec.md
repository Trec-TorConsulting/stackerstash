# Spec Delta

## ADDED Requirements

### Requirement: Tight graded-slab isolation on dark textured mats
When clean cutout runs for a graded coin slab on a dark or carbon-fiber mat, the system SHALL store a rectangular holder cutout whose opaque subject is the plastic holder (label + window), with desk/mat outside made transparent. The stored holder image SHALL NOT be the uncropped full camera frame.

#### Scenario: Small PCGS holder on carbon-fiber mat
- **WHEN** an Obverse or Reverse photo of a PCGS coin slab occupying a minority of a dark textured mat is uploaded with clean cutout
- **THEN** the stored `SLAB_FRONT` or `SLAB_BACK` (or sole rectangular face) is cropped tightly to the holder, is taller than it is wide near holder aspect, and has transparent desk outside the holder

#### Scenario: Full-frame recovery is rejected
- **WHEN** rectangular recovery would store an image whose opaque pixels fill essentially the entire frame with phone-portrait aspect and no transparent desk margin
- **THEN** that result is not accepted as a graded-slab holder companion

### Requirement: Omit bad coin circles when the window is missing
When dual extract cannot isolate the enclosed coin rim for a graded coin slab, the system SHALL store the rectangular holder companion without an `OBVERSE`/`REVERSE` circular face, rather than storing a circular mask of desk, plastic, or a holder edge sliver.

#### Scenario: Window miss drops coin face
- **WHEN** dual extract keeps or recovers a rectangular holder but coin-window detection fails or yields only a non-coin circular region
- **THEN** the item stores `SLAB_FRONT` or `SLAB_BACK` without a garbage circular `OBVERSE`/`REVERSE` for that side
