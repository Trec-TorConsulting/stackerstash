## ADDED Requirements

### Requirement: Coin-window crop prioritization for 2x2 flip Vision AI inputs
When an uploaded scan image shows a coin centered inside a 2x2 cardboard flip with wide margins, the backend Vision AI preparation pipeline SHALL generate a tight coin-window crop for the Vision AI composite while preserving full-frame OCR for any handwritten or printed flip notes.

#### Scenario: 2x2 flip reverse image is cropped to the coin window for Vision AI
- **WHEN** `identify_item` prepares a reverse image whose centered coin occupies less than half the frame inside a 2x2 flip
- **THEN** OCR runs on the full image to capture any flip annotations, and the Vision AI composite receives the tight coin-window crop so rim legends remain legible

### Requirement: Staged-media reuse between identify and item photo attachment
The vision identification response MAY return an opaque staged-media token referencing the normalized scan images in temporary storage so that saving the item on `ScanReviewScreen` can attach those photos server-side without re-uploading raw image payloads when available.

#### Scenario: Add to Vault attaches staged identify photos without re-upload
- **WHEN** `POST /api/v1/vision/identify` succeeds and returns staged photo tokens and the user taps Add to Vault
- **THEN** the client attaches the staged photos to the newly created `CollectionItem` via a lightweight server-side attach call, falling back to normal multipart upload if staged media is expired or unavailable
