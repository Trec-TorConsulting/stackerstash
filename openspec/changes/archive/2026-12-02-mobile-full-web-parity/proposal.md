# Change: Achieve Full Web Parity on Mobile (Editable ItemDetail, RBAC, Containers, Offline Queue, Sentry & WCAG)

## Why
Audit Pods 9 and 10 identified major feature-parity, RBAC, observability, and accessibility gaps preventing the Expo React Native mobile app from matching the web PWA:
- **Read-Only `ItemDetailScreen` & Broken Collaborator Invites (`P9-PAR-01`, `P9-SEC-02`):** `ItemDetailScreen.tsx:185-304` is 100% read-only (even though `api.updateItem` and `api.deletePhoto` exist unused), lacks photo add/delete/rotate/set-primary/crop, Valuation Breakdown/History, Cert Verification, Duplicate Item, and category specs cards; `VaultManagementModal.tsx:60, 126-130` discards `invite_path`/`token` (making invites dead-end), lacks deep-linked `InviteAcceptScreen`, and uses fail-open `isOwner = role === 'OWNER' || !is_shared` with zero `VIEWER` gating across mutating screens.
- **Missing Web Parity Features (`P9-PAR-02`):** Mobile lacks Containers CRUD & item assignment (`Safe -> Box -> Tube`), manual item entry without camera, photo crop/rotate tool, offline scan queue & React Query persistence (`NetInfo`), Insurance Replacement Report export/share, and account/profile/in-app Account Deletion (App Store Guideline 5.1.1(v) blocker) + real subscription tier status (instead of hardcoded `"COLLECTOR PRO"`).
- **Zero Mobile Crash Reporting (`P10-OPS-06`):** `@sentry/react-native` is not installed (appears only in `mobile/package.json:46` boilerplate `transformIgnorePatterns`), and there is no React `ErrorBoundary`.
- **Systemic Mobile Accessibility & Layout Gaps (`P9-UX-01`, `P9-UX-02`, `P9-REL-08`):** Vault screens/modals lack `accessibilityLabel`, `accessibilityRole`, `accessibilityState`, and `accessibilityLiveRegion`; icon buttons are 22–36pt (<44×44pt); `#64748B` text on `#0B0F19`/`#131B2E` (~3.8–4.1:1) fails WCAG AA; fixed `height` containers clip Dynamic Type; `KeyboardAvoidingView`, `useSafeAreaInsets()`, Android `onRequestClose`, and cross-platform pinch-to-zoom lightbox are missing.

## What Changes
- Make `ItemDetailScreen` fully editable (edit form, photo add/delete/rotate/set-primary/crop, Valuation Breakdown, History, Cert Verification via `openSafeExternalUrl`, Duplicate Item, category specs cards, `isError` retry, `useWindowDimensions()`, and cross-platform pinch-to-zoom lightbox).
- Implement functional collaborator invites (`Share.share()` + clipboard copy of `invite_path`, deep-link `stackerstash://invite/:token` -> `InviteAcceptScreen`) and strict fail-closed RBAC (`isOwner = role === 'OWNER'`, `canEdit = role === 'OWNER' || role === 'EDITOR'`) gating all mutating screens and actions.
- Add Containers CRUD & item assignment, manual item creation, photo crop/rotate tool, offline scan queue & React Query persistence with `NetInfo` offline banner, Insurance Replacement Report export/share, and in-app Account Deletion + real billing tier display.
- Install and configure `@sentry/react-native` crash reporting + React `ErrorBoundary` fallback UI.
- Remediate mobile WCAG 2.1 AA / VoiceOver / TalkBack accessibility (`accessibilityRole`, `accessibilityLabel`, `accessibilityState`, `accessibilityLiveRegion`, `>=44×44pt` touch targets, `#94A3B8` contrast `>=4.5:1`, `minHeight` for Dynamic Type, `KeyboardAvoidingView`, `useSafeAreaInsets()`, and Android `onRequestClose`).

## Impact
- **Affected specs:** `native-mobile-client`
- **Affected code:** `mobile/package.json`, `mobile/app.json`, `mobile/src/navigation/RootNavigator.tsx`, `mobile/src/screens/vault/{ItemDetailScreen,VaultHomeScreen,VaultManagementModal,FilterModal,ImportCsvScreen,ContainersScreen}.tsx`, `mobile/src/screens/scan/{GuidedScanScreen,IntakeReviewScreen}.tsx`, `mobile/src/screens/settings/SettingsScreen.tsx`, `mobile/src/components/ErrorBoundary.tsx` (new)
