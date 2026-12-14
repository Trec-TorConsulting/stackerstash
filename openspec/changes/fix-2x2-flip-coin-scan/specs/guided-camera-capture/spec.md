# Spec Delta

## ADDED Requirements

### Requirement: Coin inside a square flip is the framed subject
On PWA and native guided scan, a coin or round centered in a near-square 2x2 flip SHALL be the live subject. The overlay and detected shape SHALL follow that piece, not the cardboard. A specular hotspot on the window SHALL NOT move the overlay onto the holder or block a coin-centered still from the shutter.

#### Scenario: Cent in a bright square flip
- **WHEN** the viewfinder sees a copper cent centered in a bright near-square 2x2 on a desk
- **THEN** the overlay bounds the coin, the detected shape is a coin, and the guide sits on the cent rather than the cardboard corners

#### Scenario: Mylar hotspot does not steal the frame
- **WHEN** a clipped reflection covers part of the flip window and the coin rim is still visible
- **THEN** the overlay stays on the coin and the manual shutter still returns a still of the cent

#### Scenario: Printed coin on a trading card stays a card
- **WHEN** the outer subject matches a trading-card aspect and only prints a coin
- **THEN** the overlay stays on the outer card
