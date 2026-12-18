# Tasks

## 1. Item Detail Page (`ItemDetailPage.tsx`) KISS Refactor

- [x] 1.1 Extract `ItemPhotosPanel`, `ItemSpecsPanel`, and `ItemMoreActionsMenu` under `frontend/src/components/item/`, keeping Edit, Re-appraise, and Delete prominent and moving secondary actions (Duplicate, Syndication Export, Acoustic Ping, Record Sale) into the `More Actions` menu; verify `npx tsc --noEmit` passes.
- [x] 1.2 Add clean section tabs (**Overview & Valuation**, **Photos**, **Specs & Grading**, **History**) on `ItemDetailPage.tsx` preserving inline edit pencil, valuation lock toggle, and Privacy Blur; update and verify `itemDetail.test.tsx`, `itemDetailCoverage.test.tsx`, and `itemDetailGaps.test.tsx` pass.

## 2. Collection Vault Page (`CollectionPage.tsx`) KISS Refactor

- [x] 2.1 Extract `CollectionFilterModal` under `frontend/src/components/collection/` for category, metal, container, grading, and sort filters with active filter count badge and Clear Filters action; verify `npx tsc --noEmit` passes.
- [x] 2.2 Simplify `CollectionPage.tsx` header to Search + Filter button + `+ Scan / Add` CTA, show Bulk Actions bar only when items are selected, and streamline Grid/List cards; update and verify `collectionCoverage.test.tsx`, `collectionGaps.test.tsx`, and `collectionAndDetailIntegrity.test.tsx` pass.

## 3. Navigation & Mobile Shell (`Layout.tsx`) Cleanup

- [x] 3.1 Streamline `Layout.tsx` sidebar and mobile navigation so core destinations (**Portfolio**, **Vault**, **Scan / Add**, **Alerts**, **Settings**) are primary and secondary workflows live under a clean collapsible **Tools / More** hub while preserving all direct routes and `Cmd+K` Command Palette search; update and verify `appShellAndContainers.test.tsx`, `appRoutesAndSync.test.tsx`, and `iphonePwaShell.test.tsx` pass.

## 4. Portfolio Dashboard (`DashboardPage.tsx`) Polish & What's New

- [x] 4.1 Refine `DashboardPage.tsx` above-the-fold hierarchy (Total Value + Gain/Loss, Metal Breakdown, Portfolio History Chart, Top Holdings / Recent Activity) with consistent skeleton loading states; verify `npx vitest run` on dashboard/portfolio tests passes.
- [x] 4.2 Bump the What's New version key and entries in `frontend/src/content/whatsNew.ts` to summarize the shipped PWA KISS UX updates, and run `npx tsc --noEmit` and `npm run build` to verify the full production bundle.
