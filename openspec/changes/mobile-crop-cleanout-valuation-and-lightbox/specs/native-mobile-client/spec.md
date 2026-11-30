# Spec Delta: native-mobile-client

## ADDED Requirements

### Requirement: Mobile Full-Screen Image Lightbox with Pinch-to-Zoom
The mobile client SHALL allow users to tap any item photo on the Item Details screen to launch an interactive full-screen lightbox modal supporting pinch-to-zoom, pan, double-tap zoom, swipe navigation, and dismissal.

#### Scenario: User taps photo to open full-screen lightbox
- **WHEN** the user taps the primary hero image or a photo carousel slide on ItemDetailScreen
- **THEN** the client opens a full-screen modal displaying the high-resolution image with black backdrop, close button, and current photo indicator.

#### Scenario: User pinches to zoom and pans photo
- **WHEN** the user pinches outward on the photo within the full-screen modal
- **THEN** the image smoothly zooms up to 4x magnification, allows two-finger panning across details, and resets cleanly on double-tap or pinch-to-fit.

#### Scenario: User dismisses lightbox modal
- **WHEN** the user taps the close button or swipes down on the full-screen image
- **THEN** the modal dismisses smoothly and returns the user to the item details view.

### Requirement: In-App Valuation and Appraisal Refresh
The mobile client SHALL allow users to trigger valuation appraisal requests directly from the Item Details view and poll for completion status, displaying live progress and updating market values upon completion.

#### Scenario: User requests valuation on mobile item detail
- **WHEN** the user taps the "Appraise Value" or "Refresh Valuation" action on ItemDetailScreen
- **THEN** the client posts an appraisal request to `/valuation/items/{id}/appraise`, displays an active appraisal banner, and polls `/valuation/jobs/{job_id}` until completion.

#### Scenario: Appraisal job finishes successfully
- **WHEN** the polled appraisal job reports status `COMPLETED`
- **THEN** the client refreshes the item valuation details, updates the market value and confidence display, and dismisses the progress banner with a success toast.
