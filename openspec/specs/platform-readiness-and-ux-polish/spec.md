# platform-readiness-and-ux-polish Specification

## Purpose
Ensures complete end-to-end CRUD across accounts, containers, items, photos, and authenticated exports, enforces HMAC-signed production media access and readiness diagnostics, and delivers enterprise-grade error handling, confirmations, and accessibility polish.

## Requirements

### Requirement: Self-service account profile, password change, and deletion
The system SHALL allow authenticated users to update their display name (`PATCH /api/v1/auth/me`), change their password after verifying their current password (`POST /api/v1/auth/change-password`), and delete their account with password confirmation (`DELETE /api/v1/auth/me`) from Settings.

#### Scenario: Update display name and change password
- **WHEN** an authenticated user updates their display name or submits a valid current password and matching 8+ character new password
- **THEN** the system persists the changes, returns updated user details, and authenticates subsequent logins using the new password

#### Scenario: Incorrect current password rejected
- **WHEN** a user submits an incorrect current password to change password or delete their account
- **THEN** the system rejects the request with HTTP 400 or HTTP 403 and preserves the existing password and account

#### Scenario: Self-service account deletion removes user data
- **WHEN** an authenticated user confirms account deletion with their valid password
- **THEN** the system removes their user record and owned single-owner workspace data (cleaning up stored media files) and returns HTTP 204

### Requirement: Complete container editing, hierarchy safety, and drill-down
The system SHALL support full container creation, editing (`name`, `container_type`, `parent_id`, `location_notes`), unlimited-depth parent selection, ancestor-cycle prevention (`HTTP 400`), accurate rolled-up totals on updates, click-through item filtering (`/collection?container_id=...`), and confirmation before deleting containers.

#### Scenario: Edit container name, parent, and location notes
- **WHEN** a user edits an existing container in the Containers page to change its name, type, parent container (including nested level 3+ containers), or location notes
- **THEN** `PATCH /api/v1/catalog/containers/{container_id}` persists the changes, returns recalculated item counts/totals, and updates the container tree UI

#### Scenario: Multi-hop circular parent assignment rejected
- **WHEN** a user attempts to set container A's parent to descendant container B (creating an `A -> B -> A` cycle)
- **THEN** the system rejects the update with HTTP 400 and preserves the valid acyclic hierarchy

#### Scenario: Container card drills down to filtered items
- **WHEN** a user clicks a container's "View Items" action on the Containers page
- **THEN** the application navigates to `/collection?container_id={id}` and filters the collection to items stored in that container

### Requirement: Complete collection item edit fields, duplication, container filtering, and exports
The system SHALL allow users to edit financial (`purchase_price`, `sold_price`, `sold_date`), bullion (`metal_type`, `weight_value`, `weight_unit`, `purity`), tag, and trading card fields in Item Detail via an inline pencil icon action on the upper right corner of the details card, toggle market value re-appraisal lock via an inline lock icon action on the upper right corner of the Market Value card, clone an item (`POST /api/v1/catalog/items/{item_id}/duplicate`), filter Collection by container, map all card/financial fields in CSV import, and download CSV, JSON, and Insurance reports using authenticated requests.

#### Scenario: Edit cost basis, sold details, metal, and tags on Item Detail
- **WHEN** a user activates "Edit details" via the pencil icon button in the upper right corner of the Item Details card and updates `purchase_price`, marks `status = SOLD` with `sold_price` and `sold_date`, corrects `metal_type`/`weight_value`/`purity`, or updates `tags` and trading card attributes
- **THEN** the backend persists all updated fields, recalculates fine weight, melt value, and Dashboard realized P&L, and refreshes the item view

#### Scenario: Lock and unlock market value against scheduled re-appraisal
- **WHEN** an authorized user clicks the lock icon action in the upper right corner of the Market Value card
- **THEN** the system toggles `specs_provenance.market_value_unit = "USER"`, updates the icon and accessible label between "Lock Value" and "Value Locked", and prevents or allows background re-appraisal overwrites accordingly

#### Scenario: Clone an existing item
- **WHEN** a user clicks **Duplicate Item** on an item detail page (`POST /api/v1/catalog/items/{item_id}/duplicate`)
- **THEN** the system creates a new item copying catalog attributes (clearing unique `cert_number` and `sold_*` fields and appending `" (Copy)"` to the title) and opens the cloned item

#### Scenario: Filter collection by container and download authenticated exports
- **WHEN** a user selects a container filter on `/collection` (or loads `/collection?container_id=...`) and clicks **Export CSV** or **Export JSON**
- **THEN** the collection filters by that container and exports execute via authenticated `Authorization` fetches rather than unauthenticated browser links

### Requirement: Item photo deletion, label selection, and thumbnail storage cleanup
The system SHALL allow users on Item Detail to choose a photo label when uploading, delete individual photos with confirmation, display thumbnail derivatives in the photo strip, and delete both full-size image and thumbnail files from storage whenever a photo or item is deleted.

#### Scenario: Upload labeled photo and delete individual photo
- **WHEN** a user selects `SLAB_LABEL` or `ASSAY` while uploading an additional photo on Item Detail, or confirms deletion of an existing photo
- **THEN** the system persists the chosen label on upload, or deletes the photo record, reassigns `is_primary` if needed, and removes both image and thumbnail files from storage

#### Scenario: Item and bulk deletion clean up thumbnail files
- **WHEN** a user deletes a single item or runs bulk delete on items with photos and thumbnails
- **THEN** the system deletes both `image` and `thumbnail` files from storage alongside the database records

### Requirement: HMAC-signed production media access control
The system SHALL serve uploaded media files through coarse-bucketed expiring HMAC-signed URLs (`/media/s/<exp>/<sig>/<relative_path>`), embedding valid signatures on serialized `url`, `thumbnail_url`, `primary_photo_url`, and `primary_thumbnail_url` fields while rejecting unsigned, expired, tampered, or traversal media paths.

#### Scenario: Signed media URL serves photo when DEBUG is false
- **WHEN** an authenticated item/photo response returns a signed `/media/s/<exp>/<sig>/...webp` URL and a client requests that URL with `DEBUG=false`
- **THEN** the server validates the HMAC signature and expiration and serves the image file with HTTP 200

#### Scenario: Unsigned, tampered, or expired media URL rejected
- **WHEN** a client requests an unsigned `/media/workspaces/...` URL, a modified signature, an expired timestamp, or a path containing `..`
- **THEN** the system denies access with HTTP 403 or HTTP 404 without serving any file

### Requirement: Production readiness probe, concurrency safety, and admin job health
The system SHALL verify both database and configured Redis connectivity in `/readyz`, serialize background CSV appraisal threads on SQLite to avoid table locks, enforce production security settings when `DEBUG` is false, and surface background job health metrics in the Global Admin Portal.

#### Scenario: Readiness probe reports 503 when Redis is unreachable
- **WHEN** `GET /readyz` runs with Redis configured and Redis fails a ping check
- **THEN** `/readyz` returns HTTP 503 reporting the dependency failure

#### Scenario: Global Admin inspects background job health metrics
- **WHEN** a Global Admin views the Admin Portal overview (`GET /api/v1/admin/overview`)
- **THEN** the overview reports `pending_appraisals`, `running_appraisals`, `failed_appraisals_24h`, `deferred_ai_items`, and `recent_identifications_24h` alongside database and Redis readiness status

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

### Requirement: Safe external URL validation, encoded API paths, and fail-closed workspace isolation
The system SHALL sanitize all external URLs (`https:`/`http:` only with domain allowlists for Stripe, TCGplayer, and grading certs), encode all API path segments, fail closed to `VIEWER` on missing workspace roles, and preserve `activeWorkspaceId` on generic `403` responses.

#### Scenario: Unsafe external URL rejected before render or redirect
- **WHEN** an API payload or form contains a `javascript:`, `data:`, or untrusted `dedicated_url`, Stripe `session.url`, `tcgplayer_url`, `verification_url`, or `grounded_sources` URI
- **THEN** `sanitizeExternalUrl` rejects it, preventing `<a href>` rendering or `window.location.assign` navigation

#### Scenario: Generic 403 preserves active workspace context
- **WHEN** a `VIEWER` or non-admin triggers an HTTP `403` on an unauthorized endpoint without a `WORKSPACE_ACCESS_REVOKED` or `WORKSPACE_NOT_FOUND` error code
- **THEN** `_authorizedFetch` preserves `activeWorkspaceId` in storage and React state instead of silently falling back to the default vault

#### Scenario: Fail-closed workspace role and encoded API path parameters
- **WHEN** `getWorkspaceRole` receives `null`, `undefined`, or an unrecognized role, or an API method interpolates a route ID
- **THEN** `getWorkspaceRole` returns `"VIEWER"` and `encodePathSegment` rejects `.`/`..` and applies `encodeURIComponent`

### Requirement: Modular Settings architecture, safe BYOK hints, Stripe reconciliation, and throttled spot refresh
The system SHALL decompose `SettingsPage` into modular tab sections with loading/error states, reconcile Stripe checkout returns, omit internal Kubernetes DNS hints (`ollama.ollama.svc.cluster.local`), and restrict `POST /valuation/spots/refresh` to explicit manual clicks.

#### Scenario: Settings tabs render loading, error, and vault-isolated BYOK drafts
- **WHEN** a user switches tabs or active vaults in Settings
- **THEN** each section renders dedicated loading/retry states, hides BYOK editing from non-owners, clears unsaved credential drafts on vault change, and displays no `.svc.cluster.local` placeholder

#### Scenario: Stripe checkout return reconciliation and status banners
- **WHEN** a user returns to `/settings?tab=billing&checkout=success` or has `past_due` or `cancel_at_period_end` billing status
- **THEN** Settings polls `getBillingStatus` and `api.me` with bounded backoff, clears return params cleanly, and renders payment/cancellation alert banners

#### Scenario: Dashboard avoids mount and background spot-refresh storms
- **WHEN** `DashboardPage` mounts, the browser tab is hidden, or the device is offline
- **THEN** the client does not fire `POST /valuation/spots/refresh` automatically, polls `GET /analytics/summary` only while visible and online, and displays `realized_pnl` and accurate P&L direction

### Requirement: One-tap Coin-Show Privacy Blur mode
The frontend SHALL provide a one-tap Privacy Blur toggle in the persistent app header that masks total portfolio value, cost basis, unrealized/realized P&L, and container `location_notes` across Dashboard, Collection, Containers, and Item Detail while keeping item specs and cert lookups usable.

#### Scenario: Enabling Privacy Blur at a coin show
- **WHEN** a user clicks the Privacy Blur toggle in the header
- **THEN** all aggregate dollar balances, purchase prices, P&L figures, and container location notes immediately mask to `••••••` / `Hidden` and persist across route navigation until toggled off

### Requirement: Singular product name on user-visible documents
The PWA insurance report and generated document titles SHALL use the singular product name `Stacker Stash`.

#### Scenario: Insurance report heading
- **WHEN** a collector prints or views the vault inventory insurance report in the PWA
- **THEN** the report heading names `Stacker Stash` and does not say `Stackers Stash`

#### Scenario: Exported document metadata
- **WHEN** the system generates a tax export, thermal label PDF, dealer packet, or listing vendor field
- **THEN** the visible title, author, or vendor is `Stacker Stash`

### Requirement: First-run checklist
A signed-in user with an empty active vault SHALL see a checklist on the dashboard with three steps: add an item, import a CSV, and optionally add a vision key. Completed steps SHALL reflect vault state. Dismiss SHALL persist on the user and hide the checklist on later sessions and other browsers. The checklist SHALL NOT block Scan, Import, or the rest of the dashboard.

#### Scenario: New user sees the three steps
- **WHEN** an owner opens the dashboard for a vault with no items and the checklist is not dismissed
- **THEN** the page shows add an item, import a CSV, and add a vision key

#### Scenario: Dismiss survives reload
- **WHEN** the user dismisses the checklist and later signs in again
- **THEN** the checklist stays hidden

### Requirement: Sample items for an empty vault
An owner or editor of a vault with zero items SHALL be able to insert a fixed sample set. Each sample item SHALL be stored with `is_sample=true` and a title that begins with `Sample —`. The user SHALL be able to delete every sample item in that vault in one confirmed action. The action SHALL be refused with HTTP 409 when the vault already has any item. Sample items SHALL count toward the owner's item quota.

#### Scenario: Empty vault loads samples
- **WHEN** an editor confirms Add sample items on a vault with no items
- **THEN** the vault contains only `is_sample=true` rows whose titles start with `Sample —`

#### Scenario: Non-empty vault cannot load samples
- **WHEN** a client requests the sample set for a vault that already has an item
- **THEN** the system returns HTTP 409 and does not insert sample rows

#### Scenario: User removes the sample set
- **WHEN** the user confirms Delete sample items
- **THEN** every `is_sample=true` item in that vault is removed and real items are left in place

### Requirement: Command palette
The signed-in web app SHALL open a command palette with `Cmd+K` on macOS and `Ctrl+K` elsewhere, and from a visible Search control. The palette SHALL list destinations the current user is allowed to open and SHALL search active-vault item titles. Choosing a result SHALL navigate there. `Escape` SHALL close the palette. The palette SHALL NOT list another vault's items.

#### Scenario: Keyboard opens the palette and jumps to Scan
- **WHEN** an editor presses the shortcut and chooses Scan / Add
- **THEN** the app navigates to `/scan` and the palette closes

#### Scenario: Item search stays in the active vault
- **WHEN** the user types part of an item title that exists only in another vault
- **THEN** that item is not offered

### Requirement: Light, dark, and system theme
The web app SHALL offer Light, Dark, and System appearance in Settings. The default SHALL be System. The choice SHALL persist per browser and SHALL set the document theme before the main shell paints so the first screen matches the choice. Text on the marketing site, auth pages, and the signed-in shell SHALL meet WCAG 2.1 AA contrast in both light and dark.

#### Scenario: System theme follows the OS
- **WHEN** the saved choice is System and the OS appearance is light
- **THEN** the document uses the light theme

#### Scenario: Saved dark theme survives reload
- **WHEN** the user selects Dark and reloads
- **THEN** the document is dark without a flash of the opposite theme

### Requirement: One-tap stacker presets
Scan / Add and the empty-vault state SHALL offer one-tap presets that create or prefill an item from `GET /api/v1/catalog/items/presets`. The preset catalog SHALL include `ase-1oz`, a 1 oz silver Maple, a 10 oz silver bar, `$10` face 90% constitutional silver, a 1/10 oz American Gold Eagle, and a 1 Goldback, each with metal, purity, weight, and unit filled in. Saving a preset SHALL still require the normal item-create path and quota checks.

#### Scenario: Empty vault starts a Silver Eagle from a preset
- **WHEN** an editor activates the 1 oz American Silver Eagle preset
- **THEN** the intake form is filled with silver, 1 troy ounce, and `.999` purity, and nothing is saved until the user saves

#### Scenario: Goldback preset carries the Goldback weight
- **WHEN** an editor activates the 1 Goldback preset
- **THEN** the form uses the Goldback currency taxonomy and 1/1000 troy ounce of `.9999` gold

### Requirement: In-app feedback
A signed-in user SHALL be able to send a feedback note with the current route and an optional reply email. `POST /api/v1/feedback` SHALL store the note for operators and SHALL NOT store the bearer token, refresh cookie, or BYOK secrets. When Resend is configured the system SHALL also email `support@stackerstash.com`. The client SHALL confirm success or show the API error.

#### Scenario: User sends a note from the vault
- **WHEN** a signed-in user submits feedback from `/collection`
- **THEN** the stored row includes the user id, the route `/collection`, and the message, and does not include an API key

### Requirement: What's new
The web app SHALL show a What's New dialog the first time a signed-in user loads a given product version, listing the user-visible changes for that version. Dismiss SHALL persist in the browser for that version. Later versions SHALL show again. The dialog SHALL NOT block the dashboard after dismiss. When a release ships user-visible product changes, the version key SHALL be bumped and the dialog entries SHALL describe those changes.

#### Scenario: First visit of a version shows the dialog
- **WHEN** a signed-in user loads a version they have not dismissed
- **THEN** the dialog lists that version's notes

#### Scenario: Dismissed version stays dismissed
- **WHEN** the user dismisses the dialog and reloads the same version
- **THEN** the dialog does not open again

#### Scenario: New release bumps version and surfaces current notes
- **WHEN** a signed-in user who dismissed an older What's New version loads a newer version key after user-visible changes shipped
- **THEN** the dialog opens again and lists notes for the newer version, including platform scans, 2×2 flip coin capture, and graded-slab photo improvements when those are in that release

### Requirement: What's New stays current with shipped UX
Product releases that change user-visible web app behavior SHALL update the What's New version key and entry list in the same change that ships those behaviors, so collectors see an accurate once-per-version popup rather than stale notes from a prior release.

#### Scenario: Feature change includes What's New update
- **WHEN** a change ships a user-visible web capability that collectors should notice on next load
- **THEN** that change also bumps the What's New version key and adds or revises entries that describe the capability

### Requirement: Tabbed Item Detail layout and overflow action menu
The PWA Item Detail view SHALL organize item information into clean, scannable sections or tabs (Overview & Valuation, Photos, Specs & Grading, History & Actions) and group secondary actions (syndication export, acoustic ping, duplicate, cert lookup) into a single overflow More Actions menu while keeping Edit, Re-appraise, and Delete directly accessible.

#### Scenario: Viewing Item Detail with overflow actions
- **WHEN** an authenticated editor opens an item's detail page
- **THEN** the primary valuation, photos, and core edit/re-appraise controls are immediately visible without vertical button clutter, and secondary tools are accessible from the More Actions menu.

#### Scenario: Switching Item Detail tabs on mobile
- **WHEN** a user taps a section tab such as Specs & Grading on a mobile viewport
- **THEN** only that section's details are emphasized without losing unsaved edits or scroll context.

### Requirement: Streamlined Collection Vault toolbar and filter sheet
The PWA Collection Vault page SHALL present a single search input, a Filter trigger opening a dedicated Filter Sheet/Modal, a single primary Scan / Add action, and a contextual Bulk Actions bar that appears only when one or more items are selected.

#### Scenario: Filtering items via Filter Sheet
- **WHEN** a user clicks the Filter control on Collection Vault
- **THEN** category, metal, container, grading, and sort filters appear in a dedicated Filter Sheet with active filter count badges and a one-tap Clear Filters action.

#### Scenario: Selecting items for bulk actions
- **WHEN** a user selects one or more items in Collection Vault
- **THEN** a contextual Bulk Actions bar appears with Move, Export, and Delete actions, and disappears when selection is cleared.

### Requirement: Simplified PWA navigation and Tools hub
The PWA navigation shell SHALL keep everyday primary destinations (Portfolio, Vault, Scan / Add, Alerts, Settings) prominent in the sidebar and mobile bottom bar, while consolidating secondary workflows (Tax Center, Insurance, Submissions, Verify Lab, Deal Finder, Reports, Containers, Albums, Want-List) under a collapsible Tools / More hub without breaking direct route URLs.

#### Scenario: Accessing secondary tools from the Tools hub
- **WHEN** a user opens the Tools / More hub on mobile or desktop
- **THEN** secondary workflows are presented as clean categorized links and all existing direct routes remain reachable.

### Requirement: Clear Portfolio Dashboard hierarchy and loading states
The PWA Portfolio Dashboard SHALL present an uncluttered above-the-fold hierarchy consisting of Total Portfolio Value with Gain/Loss, Metal Breakdown, Portfolio History Chart, and Top Holdings / Recent Activity, using consistent skeleton placeholders while loading.

#### Scenario: Loading the Portfolio Dashboard
- **WHEN** the Portfolio Dashboard is fetching summary or history data
- **THEN** structured skeleton cards render in place of raw spinners and transition smoothly to populated metrics once loaded.
