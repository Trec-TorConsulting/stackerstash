# Proposal

## Why

Mobile coin tracking requires instant appraisal triggers and CoinSnap-quality imagery where distracting table surfaces, shadows, and backgrounds are cleanly removed. Currently, the iOS app lacks an image zoom lightbox and an in-app appraisal refresh trigger, while photo uploads leave visible table surfaces because the server only executes rectangular bounding-box cropping with background removal disabled.

## What Changes

- **Mobile Full-Screen Lightbox**: Tapping hero and carousel photos in `ItemDetailScreen.tsx` opens an interactive full-screen image viewer with pinch-to-zoom, pan, double-tap zoom, swipe navigation, and close button.
- **Mobile In-App Valuation Trigger**: Add `appraiseItem` and `getAppraisalJob` endpoints to mobile API client, and add an "Appraise Value" button with live status polling in `ItemDetailScreen.tsx` to refresh market values without using the PWA.
- **CoinSnap-Style Clean Cutout Cropping**: Enable clean background removal on both server and mobile:
  - Backend: Re-enable `remove_background` in `process_item_image` and `upload_item_photo` so coins are extracted with clean circular alpha masks (`extract_coin_cutout`) and slabs/cards with tight rectangular cutouts (`extract_rectangular_cutout`), completely eliminating tabletop backgrounds.
  - Mobile: Add reticle ROI guidance and bounding box pre-crop in `GuidedScanScreen.tsx` and pass `shape_hint` and `remove_background=true` during photo upload.

## Capabilities

### Modified Capabilities
- `native-mobile-client`: Adds full-screen zoomable photo lightbox modal and in-app appraisal refresh action on item details.
- `guided-camera-capture`: Adds reticle ROI pre-framing and CoinSnap-style clean background removal with circular and rectangular cutouts.
- `catalog-inventory`: Re-enables server-side background removal and transparent alpha mask generation for item photos.

## Impact

- `mobile/src/screens/vault/ItemDetailScreen.tsx`: Image tap opens interactive lightbox modal; adds live appraisal trigger button and status banner.
- `mobile/src/services/api.ts`: Adds `appraiseItem` and `getAppraisalJob`; updates `uploadPhoto` to pass `shape_hint` and `remove_background=true`.
- `mobile/src/screens/scan/GuidedScanScreen.tsx`: Uses reticle-aware framing to ensure coins and slabs fill the capture region cleanly.
- `backend/apps/catalog/image_processing.py`: Re-enables `remove_background` using circular alpha masks (`extract_coin_cutout`) and rectangular masks (`extract_rectangular_cutout`).
- `backend/apps/catalog/api.py`: Exposes `remove_background` and `shape_hint` on `/items/{item_id}/photos`.
