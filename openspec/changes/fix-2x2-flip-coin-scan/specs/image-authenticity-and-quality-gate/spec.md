# Spec Delta

## ADDED Requirements

### Requirement: Flip-window glare still returns a coin image
A specular hotspot on a 2x2 window SHALL NOT be the only reason a coin photo is dropped or left as the uncropped desk. Processing SHALL store a coin-centered image and SHALL surface a non-blocking glare warning.

#### Scenario: Hotspot on the mylar window
- **WHEN** a cent in a flip is uploaded and a white hotspot covers part of the window while the rim remains visible
- **THEN** the stored photo is centered on the cent and the quality result includes a glare warning the user can retake or override

#### Scenario: No coin rim found
- **WHEN** glare or blur leaves no detectable coin rim inside the flip
- **THEN** the system keeps the best available frame, warns that the coin was not isolated, and does not store an empty image
