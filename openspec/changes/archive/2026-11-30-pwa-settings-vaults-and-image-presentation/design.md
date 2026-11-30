# Design

## Context

Stackers Stash includes both an iOS native client and a web PWA. While the native client leverages iOS Vision framework for edge detection, the PWA previously attempted client-side subject detection via an in-browser 256px border k-means heuristic in `autoCrop.ts`. In practice, reflections on metallic coins and clear plastic PCGS/NGC slabs cause frequent clipped subjects or bloated boxes containing the background desk. Furthermore, collectible photos in the PWA are forced into 1:1 square boxes (`aspect-square` with `p-3`), causing tall slabs and wide paper notes to be rendered with massive black borders. Settings and multi-vault controls are also compressed into a single 1,500-line monolithic page without tabbed separation.

See `proposal.md` for background motivation.

## Goals / Non-Goals

**Goals:**
- Provide category-adaptive aspect ratio viewports (`aspect-[2.5/3.5]` for slabs and cards, `aspect-[3/2]` for paper currency, `aspect-square` for coins) with neutral pedestal backgrounds.
- Provide a responsive full-screen lightbox modal for high-resolution photo inspection with zoom and pan.
- Refactor `SettingsPage.tsx` into modular, URL-synced tabs: **Profile & Account**, **Vaults & Sharing**, **API Keys (BYOK)**, and **Billing & Subscriptions**.
- Implement an **All-Vaults Overview** section displaying side-by-side metric cards (item count, market value, melt value, active role) with one-click vault switching.
- Eliminate destructive client-side canvas clipping during PWA camera intake, delegating edge detection to the server's industrial OpenCV GrabCut/Hough pipeline (`auto_crop=true`) while supporting optional manual crop adjustment.

**Non-Goals:**
- Modifying backend database schemas or altering existing Django Ninja API routes (existing endpoints fully support these frontend enhancements).
- Rewriting the native iOS client (which already uses native Apple Vision and hardware zoom).

## Decisions

### 1. Tabbed Settings Architecture with URL Deep Linking
- **Choice**: Refactor `SettingsPage.tsx` to read/write a `tab` search parameter (`?tab=profile`, `?tab=vaults`, `?tab=credentials`, `?tab=billing`), defaulting to `profile`.
- **Rationale**: Enables direct navigation from sidebars, mobile headers, or notification links without scrolling through 15+ API key inputs.
- **Alternatives Considered**: Sub-routes (`/settings/profile`, `/settings/vaults`) — rejected because it would require router restructuring and break existing deep links.

### 2. Category-Adaptive Photo Containers
- **Choice**: Compute aspect ratio classes dynamically based on `item.category` and attributes:
  - `CARD` or graded slab (`grading_service` !== 'NONE'): `aspect-[2.5/3.5]`
  - `PAPER` (Currency/Banknotes): `aspect-[3/2]`
  - `COIN`, `ROUND`, `BAR`: `aspect-square`
- **Rationale**: Eliminates awkward pillarbox/letterbox gaps and allows graded slabs and banknotes to occupy the full width and height of the display container.
- **Alternatives Considered**: Fixed aspect ratio with object-cover — rejected because object-cover cuts off critical coin rims and grading cert numbers.

### 3. High-Resolution Full-Screen Lightbox
- **Choice**: Modal overlay using React Portal with keyboard accessibility (Escape to close, Left/Right arrow navigation) and CSS transform-based zoom/pan.
- **Rationale**: Allows collectors to inspect tiny mint marks, die varieties, and slab holos without downloading the file.

### 4. Non-Destructive Camera Staging
- **Choice**: In PWA camera capture, keep the high-resolution capture unclipped in staging review, passing `autoCrop: true` to `/catalog/items/{id}/photos`. Provide an interactive crop overlay in `PhotoCropRotateView.tsx` only if the user explicitly opts to adjust framing manually.
- **Rationale**: Server OpenCV GrabCut runs with full float32 LAB color distance and bilateral filters, yielding superior edge accuracy compared to 256px browser canvas clustering.

## Risks / Trade-offs

- **[Risk] High-resolution photos in lightbox consuming mobile memory** → Mitigation: Lightbox renders the full-resolution URL only upon explicit user tap to expand; regular gallery and detail views continue using optimized WebP thumbnails.
- **[Risk] Tab state desynchronization** → Mitigation: Use standard `useSearchParams` hook to keep URL state as the single source of truth for the active tab.
