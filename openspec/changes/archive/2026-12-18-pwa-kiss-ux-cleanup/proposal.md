# Proposal

## Why

Following the iOS-inspired KISS overhaul of the PWA Scan & Add flow, the remaining core PWA screens (`ItemDetailPage`, `CollectionPage`, `Layout`, and `DashboardPage`) still suffer from monolithic layouts, crowded toolbars, and deep sidebar navigation that make everyday collection management harder to understand and use than the native iOS app. Bringing these screens to the same enterprise-grade, progressive-disclosure standard will make the PWA fast, scannable, and consistent across desktop and mobile.

## What Changes

- **Item Detail (`ItemDetailPage.tsx`)**: Decompose the 2,121-line page into clean, tabbed or modular sections (**Overview & Valuation**, **Photos**, **Specs & Grading**, **Actions / History**) with a single overflow **More Actions** menu (`...`) for secondary tools (syndication export, acoustic ping, duplicate, cert lookup) while keeping **Edit**, **Re-appraise**, and **Delete** prominent.
- **Collection / Vault (`CollectionPage.tsx`)**: Replace the crowded top toolbar with a clean **Search + Filter** bar and slide-over/modal **Filter Sheet** (matching iOS `FilterModal`), a single primary **+ Scan / Add** CTA, a contextual **Bulk Actions** bar that appears only when items are selected, and cleaner scannable Grid/List cards.
- **Navigation & Mobile Shell (`Layout.tsx`)**: Streamline the 7-section, 15+ route sidebar into core everyday destinations (**Portfolio**, **Vault**, **Scan / Add**, **Alerts**, **Settings**) plus a clean **Tools / More** hub (matching iOS `MoreHubScreen`) for secondary workflows (Tax Center, Insurance, Submissions, Verify Lab, Deal Finder, Reports, Containers, Albums, Want-List).
- **Dashboard / Portfolio (`DashboardPage.tsx`)**: Establish a clear above-the-fold visual hierarchy (**Total Portfolio Value + Gain/Loss**, **Metal Breakdown**, **Portfolio History Chart**, **Top Holdings / Recent Activity**) with consistent loading skeletons and card spacing.

## Capabilities

### New Capabilities
<!-- None — this change refines existing PWA UX and layout behavior. -->

### Modified Capabilities
- `platform-readiness-and-ux-polish`: Add KISS progressive-disclosure, modular layout, overflow action menu, filter-sheet, and streamlined navigation requirements for Item Detail, Collection Vault, App Shell, and Portfolio Dashboard, while keeping What's New current with shipped UX.

## Impact

- **Frontend pages & components**: `frontend/src/pages/ItemDetailPage.tsx`, `frontend/src/pages/CollectionPage.tsx`, `frontend/src/pages/DashboardPage.tsx`, `frontend/src/components/Layout.tsx`, plus extracted modular subcomponents under `frontend/src/components/item/`, `frontend/src/components/collection/`, and `frontend/src/content/whatsNew.ts`.
- **Tests**: Existing frontend Vitest suites covering `ItemDetailPage`, `CollectionPage`, `Layout`, `DashboardPage`, and accessibility/UX polish; no backend API or database schema changes required.
