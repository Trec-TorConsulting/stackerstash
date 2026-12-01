## 1. Viewport, Modal Focus Traps & Keyboard Controls
- [ ] 1.1 Verify `frontend/index.html` viewport permits pinch-to-zoom (no `user-scalable=no` or `maximum-scale=1`).
- [ ] 1.2 Create shared accessible `Modal` wrapper (`createPortal`, focus trap, initial focus, focus restoration, body scroll lock, `Escape` dismissal) and apply to `ConfirmDialog`, `ImportWizardModal`, `GuidedCameraModal`, `Edit Draft Photo`, and `PhotoLightbox`.
- [ ] 1.3 Fix `GuidedCameraModal` Spacebar listener to ignore interactive elements, replace centered `transform: scale()` in `PhotoLightbox` with scrollable zoom panning, and add arrow-key crop panning + `aria-live` rotation status to `PhotoCropRotateView`.

## 2. Form Labels, File Inputs, ARIA Widgets & Contrast
- [ ] 2.1 Associate all ~39 `<label htmlFor>`/`id` pairs across `ItemDetailPage`, `BanknoteSpecsCard`, `CardSpecsCard`, `EstimatedGradeCard`, `CollectionPage`, and `ScanAddPage`.
- [ ] 2.2 Replace `className="hidden"` on all `<input type="file">` elements with `sr-only` + `focus-within:ring-2` and eliminate nested `<button>` inside `<Link>` in `CollectionPage`.
- [ ] 2.3 Fix `VaultSwitcher` `role="listbox"` child roles + Arrow/Escape navigation, wire `tablist`/`tabpanel` ARIA + Arrow keys in `SettingsPage` and `AdminPortalPage`, add `aria-expanded`/`aria-pressed` on accordions/toggles, and keep `ToastProvider` live regions permanently mounted with hover/focus pause.
- [ ] 2.4 Upgrade `text-slate-500` micro-copy on dark surfaces to `text-slate-400` (>= 4.5:1 WCAG AA contrast) and change `ValuationBreakdownCard` source table wrapper to `overflow-x-auto`.

## 3. Mobile PWA Layout & Touch Targets
- [ ] 3.1 Offset `ToastProvider` above mobile bottom nav, cap mobile bottom nav to `<= 5` items, fix `safe-area-inset-left/right` padding, make desktop `<aside>` sticky, and add skip-to-main link + distinct `<nav aria-label>`s in `Layout.tsx`.
- [ ] 3.2 Enforce `>= 44×44px` touch targets and always-visible mobile action controls on `ContainersPage`, `ItemDetailPage`, `CollectionPage`, and `ScanAddPage`, and add Vitest accessibility tests (keyboard navigation, focus trap, ARIA attributes).
