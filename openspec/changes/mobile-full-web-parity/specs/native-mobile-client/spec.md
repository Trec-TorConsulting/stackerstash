## ADDED Requirements

### Requirement: Editable ItemDetailScreen, collaborator invite sharing, and fail-closed mobile RBAC
The mobile client SHALL support full item editing, photo management (add, delete, rotate, set-primary, crop), valuation breakdown/history, cert links, functional collaborator invite sharing with deep-linked `InviteAcceptScreen`, and fail-closed `VIEWER` gating.

#### Scenario: User edits an item and manages photos on mobile ItemDetailScreen
- **WHEN** an `OWNER` or `EDITOR` taps Edit or photo actions on `ItemDetailScreen`
- **THEN** `api.updateItem` and photo endpoints persist edits, rotations, primary selection, and deletions, and valuation/specs cards render with `useWindowDimensions` and cross-platform pinch-to-zoom

#### Scenario: Collaborator invite sharing and strict VIEWER gating
- **WHEN** an `OWNER` creates an invite or a `VIEWER` opens Vault, Item Detail, Scan, or CSV Import
- **THEN** the `OWNER` can share/copy `invite_path` (opening `InviteAcceptScreen` via deep link), while `VIEWER`s see fail-closed read-only UI with mutating actions disabled

### Requirement: Containers CRUD, offline scan queue, insurance report, Sentry, and mobile WCAG/Dynamic Type
The mobile client SHALL provide Containers CRUD, photo crop/rotate, offline scan queue with `NetInfo` persistence, Insurance Replacement Report export, in-app Account Deletion, Sentry + `ErrorBoundary`, and WCAG/VoiceOver/TalkBack/Dynamic Type compliance.

#### Scenario: Containers CRUD, offline scan queue, and insurance report
- **WHEN** a user manages storage containers, scans offline, or exports an insurance report
- **THEN** Containers CRUD updates hierarchy, offline scans queue and replay on reconnect, and Insurance Report shares/exports cleanly

#### Scenario: Sentry crash reporting, ErrorBoundary, and VoiceOver/TalkBack accessibility
- **WHEN** an unhandled error occurs or a user enables VoiceOver/TalkBack and 200% Dynamic Type
- **THEN** `ErrorBoundary` + `@sentry/react-native` capture the error with recovery UI, all controls have >=44×44pt targets, >=4.5:1 contrast (`#94A3B8`), `minHeight` containers, `KeyboardAvoidingView`, `useSafeAreaInsets`, and `onRequestClose`
