# Tasks

## 1. PWA Photo Presentation & Interactive Lightbox

- [x] 1.1 Implement dynamic category-adaptive aspect ratios in `frontend/src/pages/ItemDetailPage.tsx` and `frontend/src/pages/CollectionPage.tsx` (`aspect-[2.5/3.5]` for slabs/cards, `aspect-[3/2]` for banknotes, `aspect-square` for coins), verifying container geometry in DOM tests.
- [x] 1.2 Add high-contrast neutral pedestal styling and subtle gradient backdrop to photo containers in `ItemDetailPage.tsx` to enhance contrast for clear acrylic slabs and metallic coins.
- [x] 1.3 Implement full-screen interactive lightbox modal in `ItemDetailPage.tsx` supporting high-resolution image rendering, tap/pinch zoom, pan, and Escape-key dismissal, verifying open and close interactions.

## 2. PWA Camera Staging & Server Auto-Crop Delegation

- [x] 2.1 Update `frontend/src/pages/ScanAddPage.tsx` and `frontend/src/components/GuidedCameraModal.tsx` to stage captured photos without destructive 256px client-side canvas clipping, delegating edge detection to server OpenCV (`auto_crop=true`).
- [x] 2.2 Integrate `PhotoCropRotateView.tsx` as an opt-in interactive manual crop adjustment tool when reviewing staged captures in `ScanAddPage.tsx`.

## 3. Tabbed Settings Architecture & Elevated Profile Management

- [x] 3.1 Refactor `frontend/src/pages/SettingsPage.tsx` into tabbed navigation (**Profile & Account**, **Vaults & Sharing**, **API Keys (BYOK)**, and **Billing & Subscriptions**) synchronized with URL query params (`?tab=...`).
- [x] 3.2 Elevate user profile details (display name, email, password update, and account deletion) into a dedicated `ProfileTab` view with immediate feedback toasts.
- [x] 3.3 Implement the All-Vaults Overview component within `VaultsTab` displaying comparative metric cards (item count, total market valuation, melt value, and owner/shared role) with one-click vault switching.

## 4. Testing & Verification

- [x] 4.1 Update `frontend/src/__tests__/itemDetailCoverage.test.tsx` and `frontend/src/__tests__/itemDetail.test.tsx` to test adaptive aspect ratios and lightbox modal opening/closing.
- [x] 4.2 Update `frontend/src/__tests__/settingsCoverage.test.tsx` to verify tab switching, deep-link navigation, profile updates, and All-Vaults switching.
- [x] 4.3 Run `cd frontend && npm test` and verify all tests pass without errors.
