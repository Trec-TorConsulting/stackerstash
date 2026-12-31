# native-mobile-client Specification

## Purpose
Provides a full-featured native iOS and Android mobile client application delivering real-time camera viewfinder detection, secure hardware-level session persistence, collection portfolio management, and seamless API-first synchronization with the backend server.

## Requirements

### Requirement: Native Camera Viewfinder with Real-Time Subject Detection
The mobile client SHALL provide a full-screen native camera viewfinder utilizing a hardware frame stream to detect collectible items (coins, slabs, banknotes, goldbacks, and trading cards) in real time from a top-down perspective, display corner-bracket guides and a live subject overlay when a subject is found, provide hardware zoom controls (1x, 2x, 3x presets), torch toggle with low-light prompting, selectable still flash mode (`Off` default), and show a thumbnail preview of the obverse capture during reverse capture. Detection SHALL use an on-device edge segmentation provider when available and SHALL fall back cleanly to chroma-aware geometric shape detection (coin, note, slab, card) without requiring a learned model to operate. There SHALL be no user-facing shape-mode switcher.

#### Scenario: Viewfinder detects circular coin
- **WHEN** the user points the camera top-down at a round coin or medallion
- **THEN** the native viewfinder identifies the circular subject, draws a subject overlay, and displays live sharpness, glare, and centering guidance

#### Scenario: Viewfinder detects elongated banknote or goldback
- **WHEN** the user points the camera top-down at an elongated currency note or goldback
- **THEN** the native viewfinder classifies the subject as a note and guides alignment without a shape-mode switcher

#### Scenario: Viewfinder detects trading card rectangle
- **WHEN** the user points the camera top-down at a trading card
- **THEN** the native viewfinder tracks a smoothed rounded-rectangle overlay to the outer card edges (not an inner text panel)

#### Scenario: User toggles camera hardware zoom preset
- **WHEN** the user taps the 2x or 3x zoom pill on the live viewfinder
- **THEN** the camera stream adjusts its zoom factor immediately while maintaining guide alignment, and auto-zoom stays off for that side only

#### Scenario: Reverse capture resets zoom to 1x
- **WHEN** the front photo completes and the screen advances to the back
- **THEN** zoom returns to 1x before auto-zoom evaluates the back, and the front thumbnail stays visible

#### Scenario: Capturing reverse with obverse reference thumbnail
- **WHEN** the user completes the obverse capture and proceeds to the reverse step
- **THEN** the viewfinder renders a thumbnail preview of the captured obverse photo in an unobtrusive corner pill and the zoom pill selection is 1x

#### Scenario: Chroma-aware geometric fallback runs when edge segmenter is unavailable
- **WHEN** the native viewfinder runs on a device or simulator without an active edge segmentation provider
- **THEN** live subject detection runs on downsampled YUV luma and chroma planes via the geometric detector without crashing or blocking capture

### Requirement: Auto-Shutter Capture with Native Haptic Feedback
The mobile client SHALL automatically trigger photo capture and fire a haptic pulse when Auto-Snap is enabled and the detected collectible remains stable, centered, and sharply focused for the lock window (subject-gated, not a blind timer). The lock window target remains on the order of a few hundred milliseconds of sustained good frames once gates pass. On the back, a green lock SHALL take the photo: the client SHALL NOT wait out a locking autofocus pass, a live shape rematch against the front, or a same-side image compare longer than a short bound (that compare fails open). Still capture SHALL use balanced quality prioritization so the shutter is not held for a maximum-quality lens settle. Auto-Snap SHALL be on by default and SHALL be turnable off. The manual shutter SHALL remain available. A short pause after the front photo SHALL keep the back from arming while the item is being flipped. The back SHALL start at 1x optical zoom.

#### Scenario: Steady subject triggers auto-snap
- **WHEN** Auto-Snap is enabled and the collectible is positioned steadily within the target framing without motion blur for the lock-ready window
- **THEN** the camera executes a high-resolution still capture, plays a native haptic success tap, and proceeds through the guided front/back flow

#### Scenario: Green back lock snaps without a focus hunt
- **WHEN** Auto-Snap is enabled, the flip pause has elapsed, and the back guide turns green
- **THEN** the still is captured without waiting for a locking autofocus settle or for the detected shape label to equal the front shape

#### Scenario: Empty frame does not auto-snap on elapsed time
- **WHEN** Auto-Snap is enabled over an empty or invalid scene long enough that a timer-only implementation would have fired
- **THEN** no automatic capture occurs

#### Scenario: Manual shutter override
- **WHEN** the user taps the manual capture button
- **THEN** the camera immediately captures a high-resolution frame regardless of auto-snap readiness

#### Scenario: Auto-snap disabled
- **WHEN** the user turns Auto-Snap off
- **THEN** the shutter does not fire by itself and soft-assist guidance can still turn the guide green

### Requirement: Guided Two-Sided Intake and Auto-Crop
The mobile client intake flow SHALL prompt sequentially for obverse (front) followed by reverse (back) captures, apply client-side dimension capping (max 2048px on the longest edge without upscaling), surface non-blocking post-capture glare warnings on Scan Review, support 90-degree photo rotation and non-destructive preview cropping, support detailed numismatic metadata fields (including graded slab certifications and valuations), and upload normalized images to the backend ingestion endpoint.

#### Scenario: Two-sided capture sequence completes
- **WHEN** the user completes the front capture of a coin
- **THEN** the intake screen displays a preview thumbnail and prompts the user to flip the item and capture the reverse face.

#### Scenario: User rotates captured photo in staging review
- **WHEN** the user taps the 90-degree rotate button on the staged photo preview
- **THEN** the photo rotates in 90-degree increments and preserves the rotated orientation for identification and upload.

#### Scenario: User catalogs graded slab item
- **WHEN** the user inspects an item in intake review and selects the slab/graded option
- **THEN** the form presents fields for grading service (PCGS, NGC, PMG, ANACS, CAC), grade value, and certificate number.

#### Scenario: AI identification provides candidate choices
- **WHEN** AI smart identification returns multiple matched candidates
- **THEN** the review screen displays an interactive candidate selector sheet allowing the user to tap and apply their preferred candidate without modal alert blocking.

#### Scenario: Post-capture glare warning appears on Scan Review
- **WHEN** a captured front or back photo exhibits localized specular glare over the subject on native Scan Review
- **THEN** Scan Review displays a non-blocking glare warning banner with a retake option while still allowing the user to proceed with identification and save.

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

### Requirement: Full Collection Browsing and Filtering
The mobile client SHALL present the user's complete collection inventory with real-time search, category filters (Coins, Bullion, Currency, Cards), and detailed item inspection views.

#### Scenario: Filter collection by category
- **WHEN** the user selects the "Goldbacks" or "Paper Currency" filter tab
- **THEN** the collection list immediately updates to display only matching items with their thumbnail, denomination, and estimated valuation.

### Requirement: Portfolio Valuation and Spot Price Dashboard
The system SHALL bind `PortfolioScreen` to the backend `compute_portfolio_summary` contract—reading uppercase spot keys (`GOLD`, `SILVER`, `PLATINUM`, `PALLADIUM`), `unrealized_pnl`, `realized_pnl`, `category_breakdown`, and `metal_breakdown`, scoping the TanStack `queryKey` by `[user?.id, currentWorkspace?.id]`, formatting amounts in `currentWorkspace.default_currency`, and rendering dynamic BYOK provider codes from `GET /settings/credentials` gated by `OWNER` role in `SettingsScreen`.

#### Scenario: PortfolioScreen renders live spot prices, P&L, and allocation
- **WHEN** an authenticated mobile user opens the Portfolio tab
- **THEN** all four precious metal spot prices, unrealized P&L, and category/metal allocation render accurately from backend fields with workspace-scoped caching

#### Scenario: Viewing spot prices and portfolio value
- **WHEN** the user navigates to the Portfolio tab
- **THEN** the client displays current Gold, Silver, and Platinum spot prices alongside total collection replacement value.

### Requirement: Resilient Photo Upload and Staged Intake Recovery
The mobile client SHALL handle photo upload network failures gracefully by preserving the item's entered metadata and staged photo files, surfacing an inline retry action without creating orphan records or forcing the user to re-enter data.

#### Scenario: Photo upload fails due to network disruption
- **WHEN** item creation succeeds or photo upload encounters a network drop or timeout
- **THEN** the review screen displays a non-blocking retry banner indicating which photo failed and allows retrying the upload directly.

### Requirement: Photo Library Import Alternative
The mobile client SHALL allow users to import multiple photos directly from the device photo library, automatically assigning Obverse and Reverse when two images are selected, and providing clear assignment or reordering controls if one, multiple, or ambiguous images are selected.

#### Scenario: User selects two photos from photo library
- **WHEN** the user opens the photo picker and selects two images
- **THEN** the client stages the first as Obverse and second as Reverse, normalizes their dimensions, and navigates to the review screen with reorder controls.

#### Scenario: User selects one photo from photo library
- **WHEN** the user selects a single image from the photo library
- **THEN** the client stages it as Obverse and prompts the user to add a Reverse photo or proceed with single-sided intake.

### Requirement: Mobile Full-Screen Image Lightbox with Pinch-to-Zoom
The mobile client SHALL allow users to tap any item photo on the Item Details screen to launch an interactive full-screen lightbox modal supporting pinch-to-zoom, pan, double-tap zoom, swipe navigation, and dismissal.

#### Scenario: User taps photo to open full-screen lightbox
- **WHEN** the user taps the primary hero image or a photo carousel slide on ItemDetailScreen
- **THEN** the client opens a full-screen modal displaying the high-resolution image with black backdrop, close button, and current photo indicator.

#### Scenario: User pinches to zoom and pans photo
- **WHEN** the user pinches outward on the photo within the full-screen modal
- **THEN** the image smoothly zooms up to 4x magnification, allows two-finger panning across details, and resets cleanly on double-tap or pinch-to-fit.

#### Scenario: User dismisses lightbox modal
- **WHEN** the user taps the close button or swipes down on the full-screen image
- **THEN** the modal dismisses smoothly and returns the user to the item details view.

### Requirement: In-App Valuation and Appraisal Refresh
The mobile client SHALL allow users to trigger valuation appraisal requests directly from the Item Details view and poll for completion status, displaying live progress and updating market values upon completion.

#### Scenario: User requests valuation on mobile item detail
- **WHEN** the user taps the "Appraise Value" or "Refresh Valuation" action on ItemDetailScreen
- **THEN** the client posts an appraisal request to `/valuation/items/{id}/appraise`, displays an active appraisal banner, and polls `/valuation/jobs/{job_id}` until completion.

#### Scenario: Appraisal job finishes successfully
- **WHEN** the polled appraisal job reports status `COMPLETED`
- **THEN** the client refreshes the item valuation details, updates the market value and confidence display, and dismisses the progress banner with a success toast.

### Requirement: Complete Web/PWA Feature Parity on Native Mobile
The system SHALL ship production-compliant iOS and Android binaries by signing Android Release builds with an external upload keystore (failing if `RELEASE_STORE_FILE`/credentials are absent rather than using `debug.keystore`), removing pre-built `main.jsbundle` from `Resources` and `AppDelegate.swift` debug overrides, populating `PrivacyInfo.xcprivacy` `NSPrivacyCollectedDataTypes`, setting `ITSAppUsesNonExemptEncryption: false` and `dwarf-with-dsym`, enabling `FLAG_SECURE` (Android) and a `SceneDelegate` blur curtain (iOS), encrypting local photo/CSV caches with `android:allowBackup="false"`, configuring `network_security_config.xml` and `NSPinnedDomains` (removing `NSAllowsLocalNetworking` in Release), and stripping unused permissions (`SYSTEM_ALERT_WINDOW`, `RECORD_AUDIO`, `READ_EXTERNAL_STORAGE`, `WRITE_EXTERNAL_STORAGE`) while intentionally retaining `NSMicrophoneUsageDescription` on iOS solely for Verification Lab acoustic coin ping capture. Beyond release hardening, the native client SHALL also match PWA authenticated feature surfaces listed under native PWA feature-surface parity, excluding only camera behavior and checkout rail.

#### Scenario: Release builds enforce store signing, privacy manifest, and screen-capture protection
- **WHEN** an Android or iOS Release build is archived and launched on a device
- **THEN** Android fails if release keystore secrets are missing, iOS loads JS from the Release bundle with populated `PrivacyInfo.xcprivacy` and dSYMs, `FLAG_SECURE` / iOS blur curtain hide sensitive vault balances on backgrounding, and no unused overlay or legacy storage permissions are requested while `NSMicrophoneUsageDescription` explains acoustic coin ping verification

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

#### Scenario: Newly required PWA surfaces are present on native
- **WHEN** a user with sufficient role and tier navigates the native app
- **THEN** Albums, Want List, Alerts, Deals, Dealer Desk, POS, Tax, Grading hubs, Emergency, Verification, and Syndication are available and functional against the shared backend APIs

### Requirement: Native soft-assist parity with PWA contracts
The PWA guided camera SHALL keep soft-assist readiness contracts (green guide, haptic on ready, on-green identify). Native Scan Capture SHALL implement soft-assist from the frame stream (green guide and haptic on ready) and SHALL NOT implement it by polling stills. Native Scan Capture SHALL NOT run on-green identify during preview. The manual shutter and library import SHALL remain available.

#### Scenario: Native Capture skips soft-assist still loops
- **WHEN** a user opens native Scan Capture and frames a steady, sharp subject
- **THEN** the guide turns green and a haptic fires without a still-sample loop and without a dashed lock ring

#### Scenario: Manual capture remains primary
- **WHEN** the user is on native Scan Capture
- **THEN** capture remains fully operable via manual shutter and library import

#### Scenario: Native does not identify during preview
- **WHEN** soft-assist is green on native Scan Capture
- **THEN** the client does not send a preview still to Vision identify

### Requirement: Canonical mobile API contracts for search, portfolio, BYOK, categories, and valuation
The mobile client SHALL send `q` (debounced with `AbortSignal`), canonical `CollectionItem.Category` and grading service enums, `market_value_unit` with single post-upload appraisal, backend-aligned `PortfolioScreen` spot/P&L/allocation fields, and properly cased BYOK provider keys.

#### Scenario: Search, category, and "NONE" slab badge contracts match backend
- **WHEN** a user searches in `VaultHomeScreen`, filters by Raw/Graded or category, or views an ungraded item
- **THEN** the client sends `?q=...` with `isError` retry handling, filters with `PAPER`/`BAR`/`ROUND`/`SLAB` and `item.is_graded`, and never renders a `"NONE"` slab badge

#### Scenario: Intake valuation, single appraisal, PortfolioScreen, and BYOK keys align
- **WHEN** a user saves a scanned item, views `PortfolioScreen`, or configures BYOK keys in `SettingsScreen`
- **THEN** `createItem` sends `market_value_unit` with `auto_appraise: false` (appraising once after upload), `PortfolioScreen` renders accurate spot/P&L/allocation, and `gemini` casing and all supported BYOK providers match the backend

### Requirement: Production-safe mobile camera capture, normalizeImage bounds, and temp-file cleanup
The mobile client SHALL never fall back to `'mock_photo_uri.jpg'`, never upscale `<2048px` images or exceed `2048px` longest edge in `normalizeImage` (failing closed on error), clean up temporary photo/CSV files via `tempFileRegistry`, and isolate workspace caches.

#### Scenario: Camera failure and normalizeImage handle errors safely without EXIF leaks
- **WHEN** `takePictureAsync` fails or `normalizeImage` processes a portrait or <2048px photo
- **THEN** no `'mock_photo_uri.jpg'` is injected, `<2048px` photos are not upscaled, portrait longest edge is capped at 2048px, and `manipulateAsync` errors fail closed without uploading raw EXIF GPS

#### Scenario: Temp media/CSV cleanup and workspace cache isolation
- **WHEN** a scan, rotation, CSV import, workspace switch, or logout completes
- **THEN** `tempFileRegistry` deletes ephemeral files from disk and `queryClient.clear()` purges prior workspace/account data

### Requirement: Editable ItemDetailScreen, collaborator invite sharing, and fail-closed mobile RBAC
The mobile client SHALL support full item editing, photo management (add, delete, rotate, set-primary, crop), valuation breakdown/history, cert links, functional collaborator invite sharing with deep-linked `InviteAcceptScreen`, and fail-closed `VIEWER` gating.

#### Scenario: User edits an item and manages photos on mobile ItemDetailScreen
- **WHEN** an `OWNER` or `EDITOR` taps Edit or photo actions on `ItemDetailScreen`
- **THEN** `api.updateItem` and photo endpoints persist edits, rotations, primary selection, and deletions, and valuation/specs cards render with `useWindowDimensions` and cross-platform pinch-to-zoom

#### Scenario: Collaborator invite sharing and strict VIEWER gating
- **WHEN** an `OWNER` creates an invite or a `VIEWER` opens Vault, Item Detail, Scan, or CSV Import
- **THEN** the `OWNER` can share/copy `invite_path` (opening `InviteAcceptScreen` via deep link), while `VIEWER`s see fail-closed read-only UI with mutating actions disabled

### Requirement: Native StoreKit / Play Billing purchase and restore
The mobile client SHALL offer Upgrade and Restore Purchases actions that use StoreKit 2 (iOS) and Google Play Billing (Android) for digital subscription SKUs mapped to backend product IDs, then call `verifyIapPurchase` before treating the user as upgraded. The client SHALL NOT claim a paid tier from a local-only status refetch that never contacted the store. Purchase and restore MUST honor single paid-rail exclusivity from `GET /billing/status`: when `source` is `STRIPE` (active), Upgrade/Restore MUST NOT start a competing IAP path; when `source` is the device store rail, Upgrade/Restore remain available for same-rail renewals and restores.

#### Scenario: Upgrade launches native product purchase
- **WHEN** an eligible user with no conflicting Stripe rail taps Upgrade on `SettingsScreen`
- **THEN** the app loads store products for the configured Stacker Stash monthly SKUs and starts a native purchase sheet for the selected product

#### Scenario: Restore contacts the store then the API
- **WHEN** the user taps Restore App Store Purchases or Restore Play Purchases and Stripe is not the locked active rail
- **THEN** the app restores transactions from the platform billing library and posts each recoverable entitlement to `/billing/iap/verify` before showing success

#### Scenario: Store unavailable fails closed
- **WHEN** store products cannot be loaded (misconfigured Connect/Play, offline store, or unsupported simulator)
- **THEN** the UI shows a clear error and does not locally grant a paid plan

#### Scenario: Stripe-locked account cannot start native upgrade
- **WHEN** `GET /billing/status` reports an active `STRIPE` source
- **THEN** Upgrade presents manage-on-web / Billing Portal guidance instead of a StoreKit/Play purchase sheet, and a `409` from verify is shown as a conflict rather than success

### Requirement: Containers CRUD, offline scan queue, insurance report, Sentry, and mobile WCAG/Dynamic Type
The mobile client SHALL provide Containers CRUD, photo crop/rotate, offline scan queue with `NetInfo` persistence, Insurance Replacement Report export, in-app Account Deletion, Sentry + `ErrorBoundary`, and WCAG/VoiceOver/TalkBack/Dynamic Type compliance.

#### Scenario: Containers CRUD, offline scan queue, and insurance report
- **WHEN** a user manages storage containers, scans offline, or exports an insurance report
- **THEN** Containers CRUD updates hierarchy, offline scans queue and replay on reconnect, and Insurance Report shares/exports cleanly

#### Scenario: Sentry crash reporting, ErrorBoundary, and VoiceOver/TalkBack accessibility
- **WHEN** an unhandled error occurs or a user enables VoiceOver/TalkBack and 200% Dynamic Type
- **THEN** `ErrorBoundary` + `@sentry/react-native` capture the error with recovery UI, all controls have >=44×44pt targets, >=4.5:1 contrast (`#94A3B8`), `minHeight` containers, `KeyboardAvoidingView`, `useSafeAreaInsets`, and `onRequestClose`

### Requirement: Native PWA feature-surface parity excluding camera and checkout rail
The native mobile client SHALL expose the same authenticated product surfaces as the PWA, except guided camera behavior and the payment checkout rail, using the same backend APIs, RBAC, and tier gates.

#### Scenario: Collector surfaces reachable from native navigation
- **WHEN** an authenticated collector opens the native app
- **THEN** they can navigate to Albums, Want List, Alerts, and Deal Finder screens that load and mutate data via the corresponding `/registry`, `/wantlist`, `/alerts`, and `/liquidity` APIs

#### Scenario: Commercial and compliance surfaces respect tier gates
- **WHEN** a `DEALER_PRO` or `DEDICATED` user opens Dealer Desk, POS, Tax, Grading, Group Grading, Emergency, Verification, or Syndication on native
- **THEN** the screens load against the same backend endpoints and feature gates as the PWA; lower tiers receive the same HTTP `402` / upgrade UX

#### Scenario: VIEWER role remains fail-closed on new surfaces
- **WHEN** a `VIEWER` opens any newly added mutating surface
- **THEN** create/update/delete actions are disabled or rejected consistently with existing mobile RBAC

#### Scenario: Camera and billing rails remain the only intentional diffs
- **WHEN** comparing PWA and native product capability matrices after this change
- **THEN** the only intentional functional diffs are guided camera soft-assist vs native capture architecture, and Stripe Checkout/Portal vs StoreKit/Play purchase UI

### Requirement: Singular Stacker Stash display name on native clients
The iOS and Android clients SHALL present the product name as singular `Stacker Stash` on the signed-out login badge, registration title, home-screen label, camera and photo permission prompts, and collaborator invite share text. Technical identifiers SHALL remain unchanged.

#### Scenario: Welcome Back login shows the singular name
- **WHEN** a signed-out user opens the native sign-in screen
- **THEN** the badge reads `STACKER STASH` above the Welcome Back heading

#### Scenario: Home screen and permission prompts use the singular name
- **WHEN** the app is installed on iOS or Android and the system asks for camera or photo access
- **THEN** the home-screen label and the permission copy say `Stacker Stash`

#### Scenario: Invite share text uses the singular name
- **WHEN** an owner shares a vault invite from the native client
- **THEN** the share title and message name `Stacker Stash` and do not say `Stackers Stash`

#### Scenario: Bundle identity stays stable
- **WHEN** the display name is corrected
- **THEN** the bundle id, URL scheme, and existing Xcode target name are not renamed

### Requirement: Resilient cached and downsampled remote image rendering on native mobile
The native mobile client SHALL render remote item photos using a disk- and memory-cached image component (`expo-image`) with native downsampling, a visible fallback placeholder on load failure, progressive thumbnail-to-full-res loading in item detail views, and automatic recovery when persisted cache entries contain expired signed media URLs.

#### Scenario: Vault list renders cached thumbnails with error fallback
- **WHEN** a user scrolls through the Vault item list on iOS or Android and a thumbnail URL fails to load or is temporarily unreachable
- **THEN** the client renders cached thumbnails from memory/disk when available, downsamples images to the display slot size, and displays a clean fallback placeholder instead of a blank box on error

#### Scenario: Expired signed URL from persisted query cache recovers on app resume
- **WHEN** the mobile app resumes with persisted TanStack Query items whose HMAC-signed `/media/s/` URLs have expired and an image load fails
- **THEN** the client triggers a bounded refetch of the affected item/list query to obtain fresh signed URLs and re-renders the image automatically without requiring manual pull-to-refresh

#### Scenario: Item detail carousel loads thumbnail progressively before full resolution
- **WHEN** a user opens `ItemDetailScreen` for an item with both `thumbnail_url` and full-size `url`
- **THEN** the hero carousel displays the cached thumbnail immediately as a placeholder while loading the full-resolution photo so the screen never flashes blank

### Requirement: Native Google, Apple, and passkey sign-in
The native sign-in and registration screens SHALL offer the same Google, Sign in with Apple, and passkey actions as the web app when those providers are configured. iOS SHALL show Sign in with Apple whenever Google is shown. Successful native sign-in SHALL use the existing secure-store session and SHALL NOT store provider tokens in AsyncStorage. The native app SHALL keep the email-and-password form.

#### Scenario: iOS sign-in offers Apple beside Google
- **WHEN** a signed-out user opens the iOS login screen and Google sign-in is configured
- **THEN** Sign in with Apple is visible on that screen

#### Scenario: Android passkey sign-in stores only the Stacker Stash session
- **WHEN** an Android user completes passkey sign-in
- **THEN** the app stores the Stacker Stash refresh token in the platform secure store and does not persist the provider identity token

### Requirement: Native More screens are real workflows
Date-titled list screens SHALL NOT satisfy the More tab. Albums, Want List, Alerts, and Verification SHALL use fields the user enters. The other More hubs SHALL open a detail view and SHALL keep the existing tier and viewer gates.

#### Scenario: New album uses the name the user typed
- **WHEN** an editor creates an album named `Morgan Dollars`
- **THEN** the album is stored with that name and the app opens it

#### Scenario: Alert rule is an explicit threshold
- **WHEN** an editor creates a silver spot rule below `30` USD
- **THEN** the rule is stored with that metal, operator, and threshold, and the screen can pause it

#### Scenario: Viewer cannot create from a More screen
- **WHEN** a `VIEWER` opens Albums or Alerts
- **THEN** create and delete actions are unavailable

### Requirement: Local native builds
The mobile project SHALL be built and installed locally with Xcode (iOS) and the Android SDK / Android Studio. The repository SHALL NOT require Expo Application Services (EAS), an Expo cloud account, `eas.json`, or EAS OTA update channels. `mobile/README.md` SHALL document local install (`make ios-install` / `npx expo run:ios --device`) and SHALL state that store listing text and screenshots are submitted by an operator with the Apple and Google accounts. This repository SHALL NOT contain store passwords or API keys.

#### Scenario: Local install path is documented
- **WHEN** a developer opens `mobile/README.md` and the repo-root `Makefile`
- **THEN** local Xcode / device install targets are documented and no EAS build or submit commands are required

### Requirement: Universal links open the native app
The site SHALL serve public Apple and Android app-link files for invite and item URLs on `stackerstash.com`, generated from build configuration. An installed app SHALL open invite acceptance from `https://stackerstash.com/invite/{token}`. Unset team id or certificate fingerprint SHALL NOT publish a guessed value.

#### Scenario: Installed app opens an invite link
- **WHEN** a device with the production app opens `https://stackerstash.com/invite/{token}`
- **THEN** the app navigates to invite acceptance for that token

#### Scenario: Well-known files are public
- **WHEN** a client requests `/.well-known/apple-app-site-association` without a session
- **THEN** the server returns the association file with a JSON content type

### Requirement: Native overlay tracks the coin inside a 2x2
Native Scan Capture SHALL track corner brackets and the subject overlay to the coin or round inside a near-square 2x2. This SHALL hold on the geometric fallback when the piece is close in brightness to the cardboard.

#### Scenario: Cent in a flip is not framed as a slab
- **WHEN** the user points Scan Capture at a 1979 cent in a bright 2x2 and no edge-segmentation model is active
- **THEN** the brackets and overlay bound the cent, and the shape passed to Scan Review is a coin

#### Scenario: Glare on the window still allows the shutter
- **WHEN** the flip window has a specular hotspot and the coin rim is visible
- **THEN** the manual shutter still captures, and the staged review photo is centered on the cent

### Requirement: Native Mobile expo-sqlite corpus and on-device OCR/barcode scanning
Native Mobile (iOS/Android) SHALL store the relational static corpus locally in `expo-sqlite` (initial `.sqlite.gz` download + transactional delta patches) and SHALL run native on-device OCR (**Apple Vision** on iOS, **Google ML Kit** on Android) plus native barcode scanning against the local SQLite database for sub-10ms offline coin-show identification.

#### Scenario: Mobile resolves coin offline at a coin show
- **WHEN** a collector scans a `1921-D Morgan Dollar` in airplane mode on iOS or Android
- **THEN** on-device OCR extracts text, `expo-sqlite` resolves the canonical coin record, physical tolerances, varieties, and spot checks in under 10 ms, and returns `gate_decision = LOCAL_PASS` with zero network requests

### Requirement: Gated live acoustic capture on iOS
The iOS client SHALL offer live acoustic capture only for items with a measured acoustic profile, SHALL submit readings for server scoring, and SHALL fail gracefully when capture is unavailable or permission is denied.

#### Scenario: No profile
- **WHEN** an iPhone user opens the Verification Lab for an item without a measured profile
- **THEN** live capture is not offered

#### Scenario: Capture unavailable
- **WHEN** a measured profile exists but microphone access is denied
- **THEN** a non-blocking message appears and manual checks remain usable

### Requirement: On-Device Apple Vision Assist and Live Slab Barcode Scanning
The iOS client SHALL detect slab barcodes and QR codes in the live camera viewfinder without requiring photo upload, prefill parsed grading service, certificate number, and grade into Scan Review, and provide on-device OCR, still barcode decode, rectangle detection, and iOS 17+ foreground subject lifting (background removal) from staged photos.

#### Scenario: Live viewfinder detects graded slab barcode
- **WHEN** the user frames a PCGS, NGC, PMG, PSA, BGS, CGC, or URL QR slab barcode in Capture
- **THEN** the app parses the barcode on-device, triggers a light haptic pulse, displays a non-blocking certificate pill, and passes the parsed cert metadata to Scan Review

#### Scenario: Collector runs on-device OCR or background removal in Scan Review
- **WHEN** the user triggers On-Device OCR or Remove Background on a staged capture in Scan Review
- **THEN** native Apple Vision extracts recognized text (including serial/cert candidates) or produces a foreground-masked cutout image locally and updates the staged preview without blocking manual save

### Requirement: Core NFC Slab Authentication and Container Tag Read/Write
The iOS client SHALL support NDEF NFC tag reading for graded slab authentication URLs and Stacker Stash container/emergency URLs, and NDEF URL writing for container/emergency tags, degrading gracefully when NFC hardware is unavailable.

#### Scenario: Collector scans an NFC slab or emergency tag
- **WHEN** the user initiates NFC scanning from Capture or Emergency Access and taps a compatible NDEF tag
- **THEN** the app parses slab certificate URLs or Stacker Stash emergency/container links and displays or routes the decoded record

#### Scenario: Writing an emergency container URL to an NFC tag
- **WHEN** an editor selects Write NFC Tag for an emergency tag in Emergency Access on a supported iPhone
- **THEN** the app writes the tag's NDEF URI record and reports success or a clear error if the tag is read-only or cancelled

### Requirement: Native Sign in with Apple, Biometric Vault Lock, and Hardware AES-GCM Cache Encryption
The iOS client SHALL wire Sign in with Apple to the native authentication flow and backend `/auth/oauth/apple` endpoint, provide an opt-in Face ID / Touch ID vault lock protecting app resume in `SettingsScreen` and an unlock overlay, and encrypt persisted query caches with native AES-GCM (`aesgcm:v1:...`) using a CSPRNG 256-bit key stored in Keychain while remaining backward-compatible with legacy cached payloads.

#### Scenario: User signs in with Apple on iOS
- **WHEN** a signed-out user taps Sign in with Apple on `LoginScreen` and completes Apple authorization
- **THEN** the client submits the Apple identity token to `/auth/oauth/apple`, stores only the Stacker Stash session in Keychain, and enters the authenticated vault; cancellation produces no error alert

#### Scenario: Biometric vault lock guards app resume
- **WHEN** a user enables Face ID / Touch ID Vault Lock in Settings and the app returns from background to active state
- **THEN** a full-screen lock overlay covers vault contents until biometric authentication succeeds or the user signs out

#### Scenario: Persisted query cache uses hardware AES-GCM encryption
- **WHEN** the client writes the offline query cache on iOS
- **THEN** the payload is encrypted with AES-GCM under a CSPRNG-generated 256-bit Keychain key, prefixed with `aesgcm:v1:`, and legacy XOR-encoded cache payloads remain readable

### Requirement: iOS WidgetKit Spot/Vault Snapshot, CoreSpotlight Indexing, and App Intents
The iOS client SHALL publish a compact spot-price and portfolio valuation snapshot (with privacy masking support) to an App Group container for WidgetKit and App Intents, index loaded vault items in CoreSpotlight with deep-link routing (`stackerstash://item/:itemId`), clear both Spotlight and widget snapshots on logout/workspace switch/401, and provide iOS App Intents for launching scan capture and querying vault summary via Siri, Shortcuts, or Action Button.

#### Scenario: Portfolio refresh updates WidgetKit snapshot
- **WHEN** `PortfolioScreen` fetches a `PortfolioSummary`
- **THEN** spot prices, computed gold/silver ratio, total market value, melt value, item count, and currency are written to the shared snapshot and widget timelines reload

#### Scenario: Spotlight search opens matching vault item
- **WHEN** vault items load in `VaultHomeScreen` and the user selects an indexed item from iOS Spotlight
- **THEN** the app opens directly to that item's detail route via `stackerstash://item/:itemId`

#### Scenario: Logout clears indexed private data
- **WHEN** the user logs out, switches workspaces, or receives HTTP 401
- **THEN** the client clears the CoreSpotlight index and wipes the shared widget snapshot

### Requirement: Core Motion Camera Level Assist and Magnetometer Pre-Screen
The mobile client SHALL provide a subtle top-down bubble level indicator in `CaptureScreen` using device motion sensors to encourage flat coin photography, and an advisory magnetometer ferromagnetic delta pre-screen in `VerificationLabCard` clearly labeled as a screening aid alongside a real neodymium magnet.

#### Scenario: Capture viewfinder shows tilt leveling feedback
- **WHEN** the user tilts the phone more than 6 degrees off flat while capturing
- **THEN** the level indicator shows the tilt angle and directional cue; within 6 degrees it indicates Level

#### Scenario: Verification Lab runs magnetometer pre-screen
- **WHEN** the user taps Mag Pre-Screen in Verification Lab
- **THEN** the client captures ambient baseline magnetic field (µT), tracks peak delta, classifies `NON_MAGNETIC`, `WEAKLY_MAGNETIC`, or `STRONGLY_MAGNETIC`, and updates the magnetic response selector with an advisory disclaimer

### Requirement: Core Bluetooth Scale Readout and Thermal Label Printing
The mobile client SHALL support scanning Bluetooth Low Energy (BLE) pocket gram scales to populate item weight in `VerificationLabCard` and printing 2x1 inch TSPL barcode/label payloads to BLE portable thermal label printers from `ItemDetailScreen` and `PosScreen`.

#### Scenario: Collector reads gram weight from BLE pocket scale
- **WHEN** the user taps BLE Scale in Verification Lab and a compatible scale peripheral broadcasts or notifies weight bytes
- **THEN** the parsed gram measurement populates the weight input and re-evaluates physical tolerances immediately

#### Scenario: Dealer prints TSPL thermal label over BLE
- **WHEN** an editor or dealer triggers Print BLE Label on an item or POS transaction
- **THEN** the client builds a valid TSPL label command buffer containing item title, metal/weight/grade metadata, and barcode/cert value, writes it in MTU-sized chunks, and reports delivery or falls back gracefully with a clear error

### Requirement: Native iOS Review Prompts, Quick-Action Menus, Form Sheets, and Entitlement Hygiene
The iOS client SHALL request native App Store review prompts only after sufficient successful scan saves with a 90-day cooldown, offer native iOS `ActionSheetIOS` quick actions on long-press of vault items, present `Containers` and `ImportCsv` modals using iOS `formSheet` presentation, remove unused `expo-camera`, and keep `Info.plist` usage descriptions and `StackerStash.entitlements` synchronized via an Expo config plugin.

#### Scenario: Long-press on vault item opens native quick-action menu
- **WHEN** a user long-presses an item card in `VaultHomeScreen` on iOS
- **THEN** a native `ActionSheetIOS` menu offers quick actions (View Details, Verify Authenticity, Print Label, Share Summary) with haptic selection feedback

#### Scenario: Store review prompt respects threshold and cooldown
- **WHEN** the user completes their 3rd successful scan save and has not been prompted within 90 days
- **THEN** the client requests a native App Store review prompt once and records the prompt timestamp

#### Scenario: Unused camera dependency removed and entitlements synchronized
- **WHEN** inspecting `mobile/package.json`, `mobile/app.json`, and `mobile/plugins/withStackersIosCapabilities.js`
- **THEN** `expo-camera` is absent, `Info.plist` usage descriptions are always synchronized, and the four paid-team-only entitlements (associated domains, Sign in with Apple, NFC NDEF, and App Group) are emitted when `STACKERS_PAID_APPLE_ENTITLEMENTS=1` so Personal Apple Development Team local builds remain signable

### Requirement: Enterprise-grade anchored viewfinder and consolidated bottom assist
The iOS `CaptureScreen` viewfinder SHALL anchor its corner-bracket target frame in the center with a dimmed outer scrim, render a 3-state lock readiness indicator (Searching, Aligning with progress bar, Locked green), animate any smoothed subject overlay with presence and shape hysteresis, debounce non-terminal guidance text, and keep the bottom zoom controls stationary without vertical layout shifts from tilt/level or cert badges.

#### Scenario: User knows when the item is in the right spot
- **WHEN** the user places an item inside the anchored center corner brackets on iOS
- **THEN** the viewfinder transitions from Searching (neutral) to Aligning (amber with visible lock progress bar) and then Locked (green + haptic) with a single steady guidance pill
