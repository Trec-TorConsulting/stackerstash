## Context
Audit Pods 6, 7A, and 7B documented widespread WCAG 2.1 Level A and AA accessibility gaps and mobile PWA layout collisions across shared UI primitives and page components.

## Goals / Non-Goals
- **Goals:**
  - Achieve WCAG 2.1 AA compliance across modals, forms, file inputs, tablists, listboxes, accordions, live regions, contrast, and mobile zoom.
  - Eliminate mobile PWA layout collisions (toast-over-nav, 6-tab overflow, safe-area asymmetry, sub-44px icon targets, off-screen desktop Sign Out).
- **Non-Goals:**
  - Redesigning the visual brand palette; contrast fixes only adjust muted text (`text-slate-500` -> `text-slate-400`) on `bg-slate-900` / `bg-slate-950`.

## Decisions
1. **Shared Accessible `<Modal>` Primitive:**
   - Implement `frontend/src/components/Modal.tsx` using `createPortal`, `role="dialog"`, `aria-modal="true"`, `document.body.style.overflow = "hidden"`, Tab/Shift+Tab focus trap, `Escape` handler, initial focus, and trigger focus restoration on close.
   - Apply to `ConfirmDialog`, `ImportWizardModal`, `GuidedCameraModal`, `Edit Draft Photo`, and `PhotoLightbox`.
   - In `GuidedCameraModal`, ignore Spacebar shutter shortcuts when `e.target` is an interactive element (`button`, `input`, `select`, `textarea`, `a`, `[role="button"]`).
   - In `PhotoLightbox`, size zoomed images dynamically inside a scrollable container instead of centered CSS `transform: scale()` so top-left edges can be panned.
2. **Form Labels, File Inputs & Interactive Semantics:**
   - Use `useId()` to associate all ~39 `<label htmlFor>` / `id` pairs across `ItemDetailPage`, `BanknoteSpecsCard`, `CardSpecsCard`, `EstimatedGradeCard`, `CollectionPage`, and `ScanAddPage`.
   - Replace `className="hidden"` on all `<input type="file">` elements with `className="sr-only"` + `focus-within:ring-2 focus-within:ring-amber-400` on the wrapping `<label>`.
   - Refactor `CollectionPage` `renderItemCard` to `<article className="relative">` with sibling `<Link>` (stretched overlay) and sibling `<button aria-pressed>` (no `<button>` inside `<a>`).
   - Add arrow-key crop panning + `aria-live` rotation announcements to `PhotoCropRotateView`.
3. **ARIA Widgets & Live Regions:**
   - Separate `VaultSwitcher` `role="listbox"` options from the "New Vault" footer `<form>` and add ArrowUp/ArrowDown/Escape handling.
   - Add `aria-controls`, `role="tabpanel"`, and ArrowLeft/ArrowRight navigation to `SettingsPage` and `AdminPortalPage` tabs; add `aria-expanded` to collapsible groups and `ValuationBreakdownCard` source comparison.
   - Keep `ToastProvider` polite/assertive live regions permanently mounted, remove nested `role="alert"` inside `aria-live="polite"`, pause timers on hover/focus, and clear evicted timers.
4. **Mobile PWA Layout & Touch Targets:**
   - Offset `ToastProvider` to `bottom-[calc(4.75rem+env(safe-area-inset-bottom,0px))] md:bottom-4`.
   - Cap mobile bottom nav to `<= 5` items, fix `pl-[env(safe-area-inset-left,0px)] pr-[env(safe-area-inset-right,0px)]`, make desktop `<aside>` `md:sticky md:top-0 md:h-screen`, add skip-to-main link + `aria-label`s on `<nav>`, and enforce `min-h-[44px] min-w-[44px]` on mobile action buttons.

## Risks / Trade-offs
- Enlarging mobile touch targets on dense thumbnail/table rows may require responsive spacing (`min-h-[44px] min-w-[44px] md:min-h-0 md:min-w-0`) or an explicit mobile action toolbar under active photos so desktop density is preserved.
