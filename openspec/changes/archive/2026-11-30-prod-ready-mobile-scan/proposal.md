# Proposal

## Why
The mobile client's Scan & Intake flow currently lacks the polish, resilience, and sensory fidelity required for production numismatic and bullion collectors. While the core React Native/Expo camera skeleton exists, it lacks essential enterprise-grade capabilities: real-time zoom controls, client-side dimension capping/optimization, non-destructive cropping/rotation review, offline/transient failure recovery during photo upload, comprehensive slab/graded coin metadata entry, and user-friendly non-blocking candidate selection. Elevating the mobile scanner to enterprise-grade and production-ready standards will drastically improve user onboarding, cataloging speed, data accuracy, and upload reliability.

## What Changes
- **Live Viewfinder & Hardware Zoom Controls**: Add 1x, 2x, and 3x zoom toggles and pinch-to-zoom gestures in the viewfinder, along with flashlight/torch control and camera session recovery.
- **Obverse Preview in Reverse Capture**: Display a non-intrusive thumbnail of the captured obverse photo while framing the reverse photo, allowing quick visual verification without breaking capture rhythm.
- **Client-Side Image Normalization & Dimension Capping**: Integrate `expo-image-manipulator` to cap captured frames to 1600px maximum dimension and compress to ~0.82–0.84 quality before network transmission, reducing memory spikes and speeding up uploads on mobile data.
- **Photo Library / Album Import Fallback**: Allow collectors to pick existing high-resolution photos from their camera roll as an alternative to live capture.
- **Interactive Intake Review & Non-Destructive Editing**: Provide a lightweight rotation (90° increments) and manual framing/crop preview in the staging review screen prior to submission.
- **Enterprise Graded Slab & Collectible Fields**: Expand the intake form to support slabbed/graded items (grading service: PCGS, NGC, PMG, ANACS, CAC; grade; certification number; purchase price; valuation).
- **Rich AI Candidate Selector UI**: Replace modal `Alert.alert` popups with an inline candidate card sheet or pill selector showing confidence badges and candidate choices when AI identification returns multiple matches.
- **Atomic Intake & Resilient Photo Upload**: Implement resilient staged upload handling so that if photo upload encounters network interruptions, the user is given explicit inline retry actions without creating orphan records or losing entered form details.
- **Full Accessibility & Production Haptic Polish**: Standardize iOS VoiceOver accessibility labels, dynamic safe-area handling across notch/Dynamic Island devices, and tactile haptic taps on capture, auto-snap lock, and item creation.

## Capabilities

### Modified Capabilities
- `native-mobile-client`: Enhance mobile camera viewfinder, auto-snap stability tracking, image upload normalization, slab/currency metadata intake, and resilient error recovery.
- `guided-camera-capture`: Align mobile camera controls (zoom presets, obverse reference thumbnail, client-side dimension bounds, and rotation controls) with production capture specifications.

## Impact
- **Mobile codebase**: `mobile/src/screens/scan/GuidedScanScreen.tsx`, `mobile/src/screens/scan/IntakeReviewScreen.tsx`, `mobile/src/services/api.ts`, and associated unit/integration tests in `mobile/src/__tests__/scan.test.tsx`.
- **Dependencies**: Leverages existing `expo-camera`, `expo-image-manipulator`, `expo-image-picker`, `expo-haptics`, and `@tanstack/react-query`.
- **Backend / APIs**: Uses existing `/catalog/items`, `/catalog/items/{id}/photos`, and `/vision/identify` endpoints with standard payloads.
