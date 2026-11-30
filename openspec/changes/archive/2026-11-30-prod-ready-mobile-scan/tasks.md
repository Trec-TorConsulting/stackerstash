# Tasks

## 1. Camera Viewfinder & Hardware Control Enhancements

- [x] 1.1 Implement discrete hardware zoom controls (1x, 2x, 3x) and torch toggle in `GuidedScanScreen.tsx`, verifying zoom state updates the `CameraView` zoom factor.
- [x] 1.2 Add persistent obverse thumbnail reference card in `GuidedScanScreen.tsx` during reverse capture step, verifying thumbnail renders upon entering step 2.
- [x] 1.3 Add photo library picker button using `expo-image-picker` in `GuidedScanScreen.tsx` to allow selecting photos from the device roll.
- [x] 1.4 Refine reticle styling with corner bracket geometry, emerald/amber lock feedback, and capture error toast messaging.

## 2. Client-Side Image Normalization & Staging Adjustments

- [x] 2.1 Integrate `expo-image-manipulator` in capture and picker flows to cap maximum dimension to 1600px and compress to 0.84 JPEG.
- [x] 2.2 Implement 90-degree clockwise image rotation in `IntakeReviewScreen.tsx` for obverse and reverse photos using `manipulateAsync`.

## 3. Enterprise Graded Slab & Collectible Intake Form

- [x] 3.1 Expand `IntakeReviewScreen.tsx` form fields to support graded slab attributes (service, grade, cert #) and financial tracking (purchase price, valuation).
- [x] 3.2 Update `mobile/src/services/api.ts` `createItem` interface and payload to ensure all slab, grading, and valuation fields are sent to the backend.

## 4. Interactive AI Candidate Selection & Resilient Upload Flow

- [x] 4.1 Replace modal `Alert.alert` in `IntakeReviewScreen.tsx` with an interactive candidate card selector showing confidence badges and one-tap selection.
- [x] 4.2 Implement upload state machine with persistent item ID and inline retry action for interrupted photo uploads.

## 5. Testing & Verification

- [x] 5.1 Expand `mobile/src/__tests__/scan.test.tsx` to test zoom preset toggling, obverse preview rendering, rotation, slab inputs, candidate selection, and upload error retry.
- [x] 5.2 Run `cd mobile && npm test` and verify all scan and mobile tests pass without errors.
