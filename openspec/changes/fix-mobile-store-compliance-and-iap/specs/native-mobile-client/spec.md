# native-mobile-client Delta Specification

## MODIFIED Requirements

### Requirement: Secure API Authentication and Workspace Management
The system SHALL store auth tokens and active workspace IDs in `expo-secure-store` with `keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY`, purge orphaned iOS Keychain entries on fresh install via a non-Keychain sentinel, clear `queryClient` and auth state on logout or global `401` expiry, invalidate queries on `switchWorkspace()`, encode all dynamic URL path parameters with `encodeURIComponent()`, enforce HTTPS-only remote URLs in `resolveMediaUrl()` in production, and provide password-verified in-app account deletion (`DELETE /api/v1/auth/me`) plus Privacy Policy and Terms of Service links in `SettingsScreen`.

#### Scenario: In-app account deletion purges local and server state
- **WHEN** an authenticated mobile user opens Settings, selects Delete Account, confirms the impact warning, and enters their current password
- **THEN** the app calls `DELETE /api/v1/auth/me`, clears `SecureStore` and `queryClient`, and resets navigation to `LoginScreen`

#### Scenario: Logout and 401 expiry prevent cross-user cache leakage
- **WHEN** a user logs out, switches workspaces, or receives an HTTP 401 response
- **THEN** `queryClient.cancelQueries()` and `queryClient.clear()` (or `invalidateQueries()` on workspace switch) execute immediately and any 401 transitions the UI back to `LoginScreen`

#### Scenario: User logs in on mobile
- **WHEN** the user enters valid credentials and submits the login form
- **THEN** the client receives an access token, stores it in secure device storage, loads the user profile via `/auth/me`, and navigates to the vault dashboard.

#### Scenario: Workspace switching
- **WHEN** the user selects a different workspace from the workspace switcher
- **THEN** the client attaches the chosen `X-Workspace-Id` header to subsequent API requests and refreshes the vault collection.

### Requirement: Portfolio Valuation and Spot Price Dashboard
The system SHALL bind `PortfolioScreen` to the backend `compute_portfolio_summary` contract—reading uppercase spot keys (`GOLD`, `SILVER`, `PLATINUM`, `PALLADIUM`), `unrealized_pnl`, `realized_pnl`, `category_breakdown`, and `metal_breakdown`, scoping the TanStack `queryKey` by `[user?.id, currentWorkspace?.id]`, formatting amounts in `currentWorkspace.default_currency`, and rendering dynamic BYOK provider codes from `GET /settings/credentials` gated by `OWNER` role in `SettingsScreen`.

#### Scenario: PortfolioScreen renders live spot prices, P&L, and allocation
- **WHEN** an authenticated mobile user opens the Portfolio tab
- **THEN** all four precious metal spot prices, unrealized P&L, and category/metal allocation render accurately from backend fields with workspace-scoped caching

#### Scenario: Viewing spot prices and portfolio value
- **WHEN** the user navigates to the Portfolio tab
- **THEN** the client displays current Gold, Silver, and Platinum spot prices alongside total collection replacement value.

### Requirement: Complete Web/PWA Feature Parity on Native Mobile
The system SHALL ship production-compliant iOS and Android binaries by signing Android Release builds with an external upload keystore (failing if `RELEASE_STORE_FILE`/credentials are absent rather than using `debug.keystore`), removing pre-built `main.jsbundle` from `Resources` and `AppDelegate.swift` debug overrides, populating `PrivacyInfo.xcprivacy` `NSPrivacyCollectedDataTypes`, setting `ITSAppUsesNonExemptEncryption: false` and `dwarf-with-dsym`, enabling `FLAG_SECURE` (Android) and a `SceneDelegate` blur curtain (iOS), encrypting local photo/CSV caches with `android:allowBackup="false"`, configuring `network_security_config.xml` and `NSPinnedDomains` (removing `NSAllowsLocalNetworking` in Release), and stripping unused permissions (`SYSTEM_ALERT_WINDOW`, `RECORD_AUDIO`, `NSMicrophoneUsageDescription`, `READ_EXTERNAL_STORAGE`, `WRITE_EXTERNAL_STORAGE`).

#### Scenario: Release builds enforce store signing, privacy manifest, and screen-capture protection
- **WHEN** an Android or iOS Release build is archived and launched on a device
- **THEN** Android fails if release keystore secrets are missing, iOS loads JS from the Release bundle with populated `PrivacyInfo.xcprivacy` and dSYMs, `FLAG_SECURE` / iOS blur curtain hide sensitive vault balances on backgrounding, and no unused microphone, overlay, or legacy storage permissions are requested

#### Scenario: Local photo and CSV caches are encrypted and excluded from device backups
- **WHEN** the mobile app caches captured photos or exported CSVs locally
- **THEN** files are encrypted at rest inside app-private storage and excluded from iCloud/Google Drive backups (`android:allowBackup="false"`)

#### Scenario: User imports collection CSV on mobile
- **WHEN** a user accesses the Import screen on the mobile app and selects a CSV file (e.g. CoinSnap export) via the system document picker
- **THEN** the mobile app parses headers, previews mapped columns, validates rows, and uploads items to the active vault with progress feedback

#### Scenario: User manages multiple vaults and collaborators on mobile
- **WHEN** a user opens the Vault management tab in the mobile client
- **THEN** the user can create new vaults, switch active vaults, invite collaborators via email, and assign roles (Owner, Admin, Member, Viewer)

#### Scenario: User applies advanced faceted filters on mobile
- **WHEN** a user opens the filter modal on the mobile collection list
- **THEN** the user can filter simultaneously by category, metal type, grading service, grade range, year range, containers, tags, and value range

#### Scenario: User configures custom AI API keys (BYOK) on mobile
- **WHEN** a user opens Settings in the mobile app and enters custom API keys (OpenAI, Anthropic, Gemini)
- **THEN** the mobile app securely persists the keys to the user's workspace credentials on the backend
