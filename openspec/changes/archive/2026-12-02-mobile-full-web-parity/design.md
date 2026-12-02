## Context
Pod 9 and Pod 10 identified the remaining parity, RBAC, observability, and accessibility gaps between the web PWA and the React Native mobile app.

## Goals / Non-Goals
- **Goals:**
  - Bring `ItemDetailScreen`, `VaultManagementModal`, Containers, manual entry, crop/rotate, offline scan queue, insurance report, and Account Deletion to full parity with Web.
  - Enforce fail-closed `OWNER`/`EDITOR`/`VIEWER` RBAC across all mobile screens.
  - Add `@sentry/react-native` + `ErrorBoundary` crash reporting and full WCAG 2.1 AA / VoiceOver / TalkBack / Dynamic Type support.
- **Non-Goals:**
  - Porting the staff-only Global Admin Portal (`AdminPortalPage`) to mobile; staff administration remains web-only.

## Decisions
1. **Editable `ItemDetailScreen` & Deep-Linked Invites (`P9-PAR-01`, `P9-SEC-02`):**
   - Add an Edit Item modal/screen wired to `api.updateItem`, photo management (add/delete/rotate/set-primary/crop), Valuation Breakdown, History, Cert Verification (`openSafeExternalUrl`), Duplicate Item, and category specs cards.
   - Replace `isOwner = currentWorkspace?.role === 'OWNER' || !currentWorkspace?.is_shared` with strict `isOwner = role === 'OWNER'` and `canEdit = role === 'OWNER' || role === 'EDITOR'`.
   - Surface `invite_path` via `Share.share()` + clipboard copy and register `stackerstash://invite/:token` -> `InviteAcceptScreen` in `RootNavigator`.
2. **Parity Features (`P9-PAR-02`):**
   - Add `ContainersScreen` (tree CRUD + item assignment), manual item creation, crop/rotate tool, `@react-native-community/netinfo` + persisted offline scan queue, Insurance Replacement Report share/export, and in-app Account Deletion + real billing tier badge.
3. **Observability & Accessibility (`P10-OPS-06`, `P9-UX-01`, `P9-UX-02`):**
   - Install `@sentry/react-native` and wrap `RootNavigator` in `ErrorBoundary`.
   - Add `accessibilityRole`/`accessibilityLabel`/`accessibilityState`/`accessibilityLiveRegion`, `>=44×44pt` hit areas (`hitSlop`), `#94A3B8` contrast, `minHeight` for Dynamic Type, `KeyboardAvoidingView`, `useSafeAreaInsets()`, Android `onRequestClose`, and `react-native-gesture-handler` + `react-native-reanimated` pinch-to-zoom.

## Risks / Trade-offs
- Adding `@sentry/react-native` and gesture-handler/reanimated native modules requires Expo dev-client rebuilds (`eas build` / `expo prebuild`); mock native modules cleanly in `mobile/jest.setup.js`.
