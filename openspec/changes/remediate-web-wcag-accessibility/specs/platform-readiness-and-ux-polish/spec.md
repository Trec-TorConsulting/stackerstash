## MODIFIED Requirements

### Requirement: Global error recovery, toast feedback, destructive confirmations, and accessibility
The frontend SHALL wrap routes in a crash-recovering ErrorBoundary, display accessible toast notifications and Retry states, confirm destructive deletions via focus-trapped modal dialogs, permit mobile pinch-to-zoom without `user-scalable=no`, and meet WCAG 2.1 AA keyboard, ARIA, contrast, and 44px touch-target standards.

#### Scenario: Failed mutation or query shows visible error feedback and retry
- **WHEN** a container update, item edit, photo rotation, Settings save, or Dashboard query fails
- **THEN** the UI surfaces a clear error toast or inline Retry banner rather than failing silently or spinning indefinitely

#### Scenario: Destructive delete requires modal confirmation
- **WHEN** a user clicks delete on an item, photo, container, or account
- **THEN** an accessible confirmation dialog explains the impact (including cascading child containers or permanent removal) before executing the delete request

#### Scenario: Mobile viewport permits pinch-to-zoom
- **WHEN** the application loads on a mobile browser
- **THEN** the HTML viewport metadata does not specify `user-scalable=no` or `maximum-scale=1.0`, allowing standard pinch-to-zoom accessibility

#### Scenario: Modals trap focus, restore focus, and support Escape without Spacebar hijack
- **WHEN** a user opens `ConfirmDialog`, `ImportWizardModal`, `GuidedCameraModal`, `Edit Draft Photo`, or `PhotoLightbox`
- **THEN** focus moves inside the dialog, Tab/Shift+Tab wraps within it, Escape closes it, focus restores on close, and Spacebar on modal buttons activates the focused button

#### Scenario: Form labels, file inputs, tablists, and accordions expose valid ARIA and contrast
- **WHEN** a keyboard or screen-reader user navigates forms, file uploads, `VaultSwitcher`, `SettingsPage`/`AdminPortalPage` tabs, or collection groups
- **THEN** all ~39 form inputs have associated `<label htmlFor>`/`aria-label`, file inputs use `sr-only` instead of `display: none`, no `<button>` is nested inside `<Link>`, tablists/accordions expose valid ARIA roles/states, and dark-theme text meets >=4.5:1 contrast

#### Scenario: Mobile PWA layout prevents toast/nav collisions and enforces 44px touch targets
- **WHEN** the app renders on a 320–375px mobile PWA viewport with notch safe areas
- **THEN** toasts appear above the `<=5`-item bottom nav, `safe-area-inset-left` and `safe-area-inset-right` apply properly, and interactive icon buttons provide >=44×44px touch targets
