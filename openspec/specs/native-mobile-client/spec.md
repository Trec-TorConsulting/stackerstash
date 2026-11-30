# native-mobile-client Specification

## Purpose
Provides a full-featured native iOS and Android mobile client application delivering real-time camera viewfinder detection, secure hardware-level session persistence, collection portfolio management, and seamless API-first synchronization with the backend server.

## Requirements

### Requirement: Native Camera Viewfinder with Real-Time Subject Detection
The mobile client SHALL provide a full-screen native camera viewfinder utilizing hardware camera streams to detect collectible items (coins, slabs, banknotes, goldbacks, and trading cards) in real time from a top-down perspective and display an adaptive geometric reticle.

#### Scenario: Viewfinder detects circular coin
- **WHEN** the user points the camera top-down at a round coin or medallion
- **THEN** the native viewfinder identifies the circular contour, locks an animated green bounding ring to the coin, and displays live sharpness and centering guidance.

#### Scenario: Viewfinder detects elongated banknote or goldback
- **WHEN** the user points the camera top-down at an elongated currency note or goldback
- **THEN** the native viewfinder adjusts the bounding reticle to match the item's elongated aspect ratio and guides user alignment.

### Requirement: Auto-Shutter Capture with Native Haptic Feedback
The mobile client SHALL automatically trigger photo capture and fire a physical haptic pulse when the detected collectible remains stable, centered, and sharply focused within the reticle for 300 milliseconds.

#### Scenario: Steady subject triggers auto-snap
- **WHEN** the collectible is positioned steadily within the target framing without motion blur for 300ms
- **THEN** the camera executes a high-resolution still capture, plays a native haptic success tap, and proceeds to the intake staging review.

#### Scenario: Manual shutter override
- **WHEN** the user taps the manual capture button
- **THEN** the camera immediately captures a high-resolution frame regardless of auto-snap readiness.

### Requirement: Guided Two-Sided Intake and Auto-Crop
The mobile client intake flow SHALL prompt sequentially for obverse (front) followed by reverse (back) captures, apply a non-destructive bounding box auto-crop preview, and upload the normalized images to the backend ingestion endpoint.

#### Scenario: Two-sided capture sequence completes
- **WHEN** the user completes the front capture of a coin
- **THEN** the intake screen displays a preview thumbnail and prompts the user to flip the item and capture the reverse face.

### Requirement: Secure API Authentication and Workspace Management
The mobile client SHALL authenticate against the backend `/auth/` endpoints, securely persist the access token in hardware-backed device storage (iOS Keychain / Android Keystore), and support switching active workspaces.

#### Scenario: User logs in on mobile
- **WHEN** the user enters valid credentials and submits the login form
- **THEN** the client receives an access token, stores it in secure device storage, loads the user profile via `/auth/me`, and navigates to the vault dashboard.

#### Scenario: Workspace switching
- **WHEN** the user selects a different workspace from the workspace switcher
- **THEN** the client attaches the chosen `X-Workspace-Id` header to subsequent API requests and refreshes the vault collection.

### Requirement: Full Collection Browsing and Filtering
The mobile client SHALL present the user's complete collection inventory with real-time search, category filters (Coins, Bullion, Currency, Cards), and detailed item inspection views.

#### Scenario: Filter collection by category
- **WHEN** the user selects the "Goldbacks" or "Paper Currency" filter tab
- **THEN** the collection list immediately updates to display only matching items with their thumbnail, denomination, and estimated valuation.

### Requirement: Portfolio Valuation and Spot Price Dashboard
The mobile client SHALL display total vault valuation, historical net worth charts, asset allocation breakdowns, and live precious metal spot prices synced from the backend valuation endpoints.

#### Scenario: Viewing spot prices and portfolio value
- **WHEN** the user navigates to the Portfolio tab
- **THEN** the client displays current Gold, Silver, and Platinum spot prices alongside total collection replacement value.
