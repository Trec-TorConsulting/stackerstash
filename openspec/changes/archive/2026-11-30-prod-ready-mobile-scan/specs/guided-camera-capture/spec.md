# Spec Delta: guided-camera-capture

## MODIFIED Requirements

### Requirement: Live alignment reticle and zoom controls
The system (PWA and native mobile clients) SHALL provide a live camera viewfinder with category-adaptive alignment reticles (circular for coins/rounds, 5:7 rounded rectangle for trading cards, vertical rectangle for slabs/bars, and wide rectangle for paper currency) and hardware zoom controls (1x, 2x, 3x presets and continuous zoom fallback).

#### Scenario: Opening guided camera for a coin
- **WHEN** a user selects "Take Photo" or "Guided Scan" for a coin
- **THEN** the live viewfinder opens with a centered circular reticle, zoom slider/presets, and torch toggle (when supported by device hardware)

#### Scenario: Selecting trading card reticle mode
- **WHEN** a user switches the reticle mode to Card or opens guided capture for a trading card
- **THEN** the live viewfinder renders a vertical rounded-rectangle reticle with approximately 5:7 (2.5" x 3.5") aspect ratio

#### Scenario: User switches zoom level in viewfinder
- **WHEN** a user taps the 2x zoom button in the viewfinder
- **THEN** the camera viewfinder applies 2x zoom smoothly without shifting reticle center

### Requirement: Guided Front and Back capture flow
The camera flow SHALL guide the user to capture **Front (Obverse)** first, display an auto-cropped local preview when enabled, show a persistent thumbnail of the front capture while framing **Back (Reverse)**, allow 90-degree rotational adjustment during staging review, while allowing single-photo completion for bars or slabs, retaining the normalized uncropped capture for authoritative server-side vault trimming unless the user manually crops or undoes auto-crop.

#### Scenario: Capturing Front and Back of a raw coin
- **WHEN** the user captures the Front (Obverse) photo with auto-crop enabled
- **THEN** the camera locks a preview thumbnail, advances the prompt to "Now capture Back (Reverse)", and retains the normalized uncropped original for upload with `auto_crop=true`

#### Scenario: Reviewing and rotating staged photo
- **WHEN** the user reviews staged captures on mobile and taps the rotate action
- **THEN** the selected photo orientation rotates by 90 degrees clockwise and updates the preview thumbnail
