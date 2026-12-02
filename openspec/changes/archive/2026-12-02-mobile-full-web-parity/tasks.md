## 1. Editable ItemDetailScreen, Collaborator Invites & Fail-Closed RBAC
- [x] 1.1 Add Edit Item form/modal, photo management (add, delete, rotate, set-primary, crop), Valuation Breakdown, History, Cert Verification (`openSafeExternalUrl`), Duplicate Item, and category specs cards to `ItemDetailScreen`.
- [x] 1.2 Fix `ItemDetailScreen` `isError` retry state, replace `width: 380` / static `Dimensions.get('window')` with `useWindowDimensions()`, and implement cross-platform pinch-to-zoom lightbox.
- [x] 1.3 Surface `invite_path` in `VaultManagementModal` with `Share.share()` + clipboard copy, add `InviteAcceptScreen` with `stackerstash://invite/:token` deep linking in `RootNavigator`, and require confirmation before revoking pending invites.
- [x] 1.4 Enforce fail-closed RBAC (`isOwner = role === 'OWNER'`, `canEdit = role === 'OWNER' || role === 'EDITOR'`) across `VaultManagementModal`, `VaultHomeScreen`, `ItemDetailScreen`, `GuidedScanScreen`, `IntakeReviewScreen`, and `ImportCsvScreen`.

## 2. Containers, Offline Queue, Insurance Report & Account Lifecycle
- [x] 2.1 Implement `ContainersScreen` (CRUD + item assignment), manual item creation flow, and photo crop/rotate tool.
- [x] 2.2 Implement offline scan queue and React Query persistence backed by `@react-native-community/netinfo` with an offline status banner.
- [x] 2.3 Implement Insurance Replacement Report export/share and wire real subscription tier status + in-app Account Deletion in `SettingsScreen`.

## 3. Sentry Crash Reporting & WCAG / VoiceOver / TalkBack Accessibility
- [x] 3.1 Install `@sentry/react-native` and wrap `RootNavigator` in a crash-recovering `ErrorBoundary`.
- [x] 3.2 Add `accessibilityRole`, `accessibilityLabel`, `accessibilityState`, and `accessibilityLiveRegion` across all Vault, Scan, and Settings screens/modals, enforce `>=44×44pt` touch targets, upgrade `#64748B` text to `#94A3B8`, and replace fixed `height` styles with `minHeight` for Dynamic Type.
- [x] 3.3 Wrap forms in `KeyboardAvoidingView` (`keyboardShouldPersistTaps="handled"`), apply `useSafeAreaInsets()` to lightbox/modals/permission views, and add Android `onRequestClose` to all `<Modal>`s.
