# Spec Delta

## ADDED Requirements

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
The web app SHALL show a What's New dialog the first time a signed-in user loads a given product version, listing the user-visible changes for that version. Dismiss SHALL persist in the browser for that version. Later versions SHALL show again. The dialog SHALL NOT block the dashboard after dismiss.

#### Scenario: First visit of a version shows the dialog
- **WHEN** a signed-in user loads a version they have not dismissed
- **THEN** the dialog lists that version's notes

#### Scenario: Dismissed version stays dismissed
- **WHEN** the user dismisses the dialog and reloads the same version
- **THEN** the dialog does not open again
