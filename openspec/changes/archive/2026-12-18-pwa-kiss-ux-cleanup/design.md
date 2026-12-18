# Design

## Context

See `proposal.md` for motivation. The PWA currently concentrates large amounts of UI state and JSX in `ItemDetailPage.tsx` (2,121 lines), `CollectionPage.tsx` (1,342 lines), `Layout.tsx` (940 lines), and `DashboardPage.tsx` (685 lines), whereas the native iOS client (`CaptureScreen`, `ScanReviewScreen`, `VaultHomeScreen`, `FilterModal`, `MoreHubScreen`) achieves higher clarity through modular views, filter modals, and progressive disclosure.

## Goals / Non-Goals

**Goals:**
- Decompose `ItemDetailPage.tsx` into focused section components (Overview/Valuation, Photos, Specs & Grading, More Actions menu) while preserving all existing inline edit, lock, photo-upload, and delete contracts.
- Replace `CollectionPage.tsx` toolbar sprawl with a compact Search + Filter button + `+ Scan / Add` header, a dedicated `CollectionFilterModal`, and a selection-driven Bulk Actions bar.
- Simplify `Layout.tsx` navigation into Core destinations + a collapsible `Tools` / `More` hub, keeping all existing routes (`/tax`, `/insurance`, `/submissions`, `/verification`, `/deals`, `/reports`, `/containers`, `/albums`, `/wantlist`, etc.) intact.
- Standardize `DashboardPage.tsx` cards, spacing, and skeleton loading states, and bump `whatsNew.ts` in the shipping PR.

**Non-Goals:**
- Changing backend API endpoints, database schemas, or RBAC/workspace isolation rules.
- Removing any existing feature or route — secondary features remain accessible via the Tools / More hub and `Cmd+K` Command Palette.

## Decisions

- **Modular subcomponents over monolithic pages**: Extract `frontend/src/components/item/*` and `frontend/src/components/collection/*` (matching the existing `components/scan/` pattern) so each view stays under ~500 lines and is independently testable.
  - *Alternative*: Keeping everything in single page files with CSS-only hiding. Rejected because it leaves state and JSX tangled and hard to maintain.
- **Filter Sheet / Modal on Collection Vault**: Move multi-facet filters (category, metal, container, grading service, sort) into a focused modal/drawer with an active-filter badge count on the trigger button, mirroring the iOS `FilterModal`.
  - *Alternative*: Keeping all `<select>` dropdowns inline in the toolbar. Rejected because it wraps awkwardly on mobile and tablets.
- **Overflow Menu (`...`) on Item Detail**: Keep **Edit**, **Re-appraise**, and **Delete** top-level; move secondary tools (Duplicate, Syndication Export, Acoustic Ping, Cert Lookup, Record Sale) into an accessible dropdown/sheet menu.
- **Preserve all routes & keyboard shortcuts**: Grouping secondary links under a collapsible `Tools` section in `Layout.tsx` (and mobile `More` tab) reduces visual noise without breaking bookmarks, `Cmd+K` Command Palette, or existing route tests.

## Risks / Trade-offs

- **Existing Vitest selectors**: Moving inline controls into tabs, modals, or overflow menus may require updating test queries that previously assumed all controls were always mounted in the initial DOM.
  - *Mitigation*: Update affected Vitest suites alongside each page refactor and preserve `aria-label`, `data-testid`, and Privacy Blur / RBAC contracts.
- **Discoverability of secondary tools**: Hiding niche buttons in a `More Actions` menu or `Tools` hub could surprise power users.
  - *Mitigation*: Keep `Cmd+K` Command Palette indexing all destinations and label menus clearly.
