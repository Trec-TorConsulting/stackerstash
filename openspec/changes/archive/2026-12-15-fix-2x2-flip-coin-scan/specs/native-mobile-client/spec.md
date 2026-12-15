# Spec Delta

## ADDED Requirements

### Requirement: Native overlay tracks the coin inside a 2x2
Native Scan Capture SHALL track corner brackets and the subject overlay to the coin or round inside a near-square 2x2. This SHALL hold on the geometric fallback when the piece is close in brightness to the cardboard.

#### Scenario: Cent in a flip is not framed as a slab
- **WHEN** the user points Scan Capture at a 1979 cent in a bright 2x2 and no edge-segmentation model is active
- **THEN** the brackets and overlay bound the cent, and the shape passed to Scan Review is a coin

#### Scenario: Glare on the window still allows the shutter
- **WHEN** the flip window has a specular hotspot and the coin rim is visible
- **THEN** the manual shutter still captures, and the staged review photo is centered on the cent
