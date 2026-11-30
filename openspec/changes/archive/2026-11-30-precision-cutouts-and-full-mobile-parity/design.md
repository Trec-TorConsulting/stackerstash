# Design: Precision Cutouts Across All Collectible Types & 100% Mobile Feature Parity

## Architecture Overview

This design addresses two key objectives:
1. **Precision Computer Vision & Image Cutout Engine**: Upgrades backend image processing in `backend/apps/catalog/image_processing.py` to extract clean, transparent, centered cutouts across all physical collectible types (coins, graded slabs, paper banknotes, precious metal bars, and cards).
2. **Mobile App 100% Feature Parity**: Extends the React Native iOS/Android app to provide the complete suite of capabilities present in the PWA/Web client (CSV import, multi-vault administration, collaborator roles, advanced search filters, and BYOK AI keys).

```
[Mobile / Web Client]
   │
   ├─► Intake / Upload (with shape_hint: coin | slab | note | bar | card)
   │     │
   │     ▼
   │  [Backend: image_processing.py]
   │     ├─► Coin/Round: detect_circular_coin ──► 1:1 square canvas, ~98% fill, alpha mask
   │     ├─► Graded Slab: detect_card_rectangle ──► Outer slab cutout + inner coin circular cutout
   │     ├─► Banknote: 4-point contour ──► Homography perspective deskewing to flat rectangle
   │     └─► Bar/Card: minAreaRect + rounded corners ──► Alpha transparency clip
   │
   └─► Complete Feature Parity:
         ├─► CSV Import (expo-document-picker -> /catalog/import/csv)
         ├─► Multi-Vault & Roles (Workspace Switcher & Collaborators list)
         ├─► Advanced Faceted Filtering (Category, Metal, Grade, Service, Containers, Tags)
         └─► Settings & BYOK Keys (OpenAI, Anthropic, Gemini credential management)
```

## Detailed Component Design

### 1. Computer Vision Precision Cutouts

#### Circular Coins & Rounds (`COIN`, `BULLION`)
- Detect center $(cx, cy)$ and radius $r$ using CLAHE + Sobel radial-normal alignment (`detect_circular_coin`).
- Canvas normalization: Pad into an exact 1:1 square canvas where the coin occupies 96–98% of the width/height (2–4px padding), matching CoinSnap.
- Alpha channel: Apply a smooth 1.5px Gaussian anti-aliased radial mask. Outside pixels are $100\%$ transparent (`A=0`), allowing dark and light themes to render naturally.

#### Graded Slabs (`SLAB`)
- Outer slab: Locate the 4 corners of the plastic holder with `detect_card_rectangle` and clip tabletop background with clean rounded corners ($r \approx 12\text{px}$).
- Inner coin isolation: In addition to the full slab photo, run `detect_circular_coin` within the inner 75% region of the slab. Extract a centered circular cutout of the enclosed coin so gallery cards can display the magnified coin while the details screen displays both the full slab and the coin.

#### Paper Currency & Banknotes (`CURRENCY`, `GOLDBACK`)
- Corner detection: Find largest quadrilateral contour with high aspect ratio ($\approx 2.1:1$ to $2.7:1$).
- Perspective deskewing: Compute homography matrix using `cv2.getPerspectiveTransform` and warp the image using `cv2.warpPerspective` to correct camera tilt and keystoning.
- Output: Crisp rectangular note with transparent borders and clean edges.

#### Precious Metal Bars & Trading Cards (`BULLION`, `CARD`)
- Oriented bounding box detection via `cv2.minAreaRect`.
- Apply an anti-aliased mask with rounded corners ($0.05$ corner ratio for cards, $0.08$ for cast/minted bars).

### 2. Mobile Feature Parity Components

#### CSV Import (`mobile/src/screens/vault/ImportCsvScreen.tsx`)
- Integrates `expo-document-picker` to select `.csv` files from iOS Files / iCloud / Android storage.
- Reads CSV headers and rows, previews mapped fields (Name, Year, Denomination, Grade, Purchase Price, Photos), and calls `api.importCsv(formData)`.
- Displays real-time progress banner and imported item counts.

#### Vault & Collaborator Management (`mobile/src/screens/vault/VaultManagementModal.tsx`)
- Allows creating new vaults, renaming vaults, and switching active workspace.
- Renders vault members list with roles: Owner, Admin, Member, Viewer.
- Allows sending email invitations to collaborators and changing member access.

#### Advanced Faceted Filtering (`mobile/src/screens/vault/FilterModal.tsx`)
- Filter options: Category pills, Metal Type (Gold, Silver, Platinum, Copper), Graded vs Raw, Grading Service (PCGS, NGC, PMG, ANACS, PSA), Year Range slider/inputs, Containers dropdown, and Tags.
- Integrates directly with `VaultHomeScreen` query parameters.

#### Settings & BYOK Keys (`mobile/src/screens/settings/SettingsScreen.tsx`)
- User Profile management (name, email, avatar).
- BYOK (Bring Your Own Key) for AI identification & appraisals: input and save personal OpenAI, Anthropic, and Google Gemini API keys.
