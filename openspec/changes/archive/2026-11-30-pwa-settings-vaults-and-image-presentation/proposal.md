# Proposal

## Why

The current PWA (Progressive Web App) frontend exhibits several user-facing rough edges that degrade the user experience on both desktop and mobile web:
1. **Flawed PWA Image Cropping**: The built-in client-side canvas auto-crop heuristic (`autoCrop.ts`) relies on a 256px outer-border color-clustering algorithm. On real-world coins with metallic glare, textured desks/mats, drop shadows, or clear PCGS/NGC slab plastics, it produces erratic bounding boxes that cut off the item or capture excessive desk clutter.
2. **Suboptimal Item Image Presentation**: Collectible images in the item detail and collection views are constrained to rigid 1:1 square boxes (`object-contain p-3` on a dark canvas). Graded slabs, paper currency notes, and trading cards appear severely shrunken with large black letterbox bars, and there is no interactive zoom/lightbox to examine fine numismatic or grading details.
3. **Monolithic & Buried Settings**: Profile settings (display name, password, account deletion), multi-vault configuration, member sharing, and 15+ BYOK API keys are all crammed into a single 1,500-line monolithic page without tabbed navigation, making essential profile and vault management difficult to locate.
4. **Lack of an All-Vaults Overview Hub**: Users managing multiple vaults have no consolidated dashboard to view aggregate values, item distributions, and quick-switching options across all their collections.

Resolving these issues will deliver an enterprise-grade, clean, and intuitive web experience that matches the precision of the native mobile app.

## What Changes

- **PWA Dynamic Photo Framing & High-Res Lightbox**:
  - Dynamically adapt item photo containers according to collectible shape and category: `aspect-[2.5/3.5]` for graded slabs and cards, `aspect-[3/2]` for paper currency notes, and `aspect-square` for raw round coins and rounds.
  - Implement a neutral, subtle pedestal/mat backdrop so transparent slab plastics and dark metallic coins stand out cleanly without dark edge bleeding.
  - Add a full-screen tap/click lightbox modal supporting smooth zoom and pan for high-resolution obverse and reverse inspection.
- **PWA Camera Edge-Detection Alignment**:
  - Deprecate aggressive client-side canvas auto-cropping in the PWA camera intake. The client preview will show the uncropped capture or reticle framing, while delegating high-precision edge-detection, GrabCut segmentation, and tilt deskewing to the server-authoritative OpenCV pipeline (`process_item_image`).
  - Provide an interactive rectangular crop adjustment overlay in the PWA review step for optional manual refinement before saving.
- **Modular Tabbed Settings Architecture**:
  - Refactor `SettingsPage.tsx` into four distinct, accessible tabs:
    1. **Profile & Account**: Display name, user email, password update, and account deletion.
    2. **Vaults & Sharing**: Active vault settings, currency selection (`USD`, `EUR`, `GBP`, `CAD`, `AUD`), default vault selector, auto-sort classification toggle, team member invites, and role management (`EDITOR` vs `VIEWER`).
    3. **API Keys (BYOK)**: Grouped and encrypted credential management (AI Vision, Price Guides, Marketplaces, Collectible Cards).
    4. **Billing & Subscriptions**: Current subscription tier, usage quotas, Stripe portal access, and plan upgrades.
- **Consolidated All-Vaults Dashboard**:
  - Add an "All Vaults" management view displaying side-by-side metric cards for all user workspaces (item count, total market valuation, melt value, and owner/shared role) with one-click vault switching.

## Capabilities

### Modified Capabilities
- `catalog-inventory`: Add requirements for category-adaptive photo framing, high-resolution detail lightbox, and neutral display pedestal.
- `guided-camera-capture`: Update PWA intake requirements to delegate subject edge-detection and cropping to server-authoritative computer vision, avoiding destructive client-side canvas clipping while supporting manual crop refinement.
- `vault-sharing-and-roles`: Add requirements for a structured tabbed settings interface, elevated profile management, and a multi-vault overview dashboard.

## Impact

- **Frontend**:
  - Refactor `frontend/src/pages/SettingsPage.tsx` into modular tab components (`ProfileTab`, `VaultsTab`, `CredentialsTab`, `BillingTab`).
  - Update `frontend/src/pages/ItemDetailPage.tsx` and `frontend/src/pages/CollectionPage.tsx` for adaptive aspect ratios, neutral mat backdrops, and lightbox modal.
  - Update `frontend/src/pages/ScanAddPage.tsx` and `frontend/src/components/GuidedCameraModal.tsx` to streamline PWA camera capture without brittle client-side canvas clipping.
- **Backend**:
  - No database migration or API schema changes required; leverages existing `/catalog/items/{id}/photos` server auto-crop pipeline and `/auth/workspaces` endpoints.
- **Tests**:
  - Expand frontend test suites (`settingsCoverage.test.tsx`, `itemDetailCoverage.test.tsx`, `autoCropIntake.test.tsx`) to verify tabbed navigation, lightbox interactions, and server auto-crop delegation.
