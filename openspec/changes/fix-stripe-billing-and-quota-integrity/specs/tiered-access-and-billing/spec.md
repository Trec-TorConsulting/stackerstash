# Spec Delta

## Purpose
Ensures transactional billing integrity across Stripe webhooks, account deletion, admin tier overrides, dedicated server provisioning, and concurrent vault/item quota enforcement.

## MODIFIED Requirements

### Requirement: Owned-vault quota enforcement
When tier enforcement is active, the system SHALL acquire an owner row lock (`select_for_update`) inside `@transaction.atomic` before counting owned vaults, capping vaults by active tier (`1` on `FREE`, `10` on `PLUS`, unlimited on `UNLIMITED`/`DEDICATED`) and returning HTTP `402` on overflow while excluding collaborator memberships on other users' vaults.

#### Scenario: Free user blocked from creating a second owned vault
- **WHEN** a `FREE` user who already owns `1` vault calls `POST /api/v1/auth/workspaces`
- **THEN** the system rejects the request with HTTP 402 and structured code `PLAN_LIMIT_REACHED` (`limit_type: "vaults"`)

#### Scenario: Plus user can create up to ten owned vaults
- **WHEN** a `PLUS` (`$9.99/mo`) user owns `9` vaults and creates a `10`th vault, then attempts an `11`th vault
- **THEN** the `10`th vault succeeds with HTTP 201 and the `11`th vault is rejected with HTTP 402

#### Scenario: Shared collaborator memberships do not count toward owned-vault quota
- **WHEN** a `FREE` user owns `1` personal vault and accepts invitations to `3` shared vaults as `EDITOR` or `VIEWER`
- **THEN** all `3` shared vault acceptances succeed without hitting the `1`-vault ownership limit

#### Scenario: Concurrent vault creation requests cannot bypass Free tier cap
- **WHEN** a `FREE` user with `0` vaults sends two concurrent `POST /api/v1/auth/workspaces` requests
- **THEN** the `select_for_update` owner lock serializes the checks so one request succeeds (HTTP 201) and the second is rejected with HTTP 402

### Requirement: Active catalog-entry item quota enforcement
When tier enforcement is active, the system SHALL acquire an owner row lock (`select_for_update`) inside `@transaction.atomic` before counting non-`SOLD` entries across item creation, reactivation, duplication, and CSV imports, enforcing the `100`-item `FREE` cap and preserving existing records on downgrade.

#### Scenario: Free vault allows 100 active entries including multi-unit lots
- **WHEN** a `FREE` user catalogs `100` active entries (including a quantity-`20` coin tube counted as `1` entry) and attempts to create a `101`st non-`SOLD` item
- **THEN** the first `100` entries succeed and the `101`st entry is rejected with HTTP 402 (`limit_type: "items"`)

#### Scenario: Sold items do not consume active quota unless reactivated
- **WHEN** a `FREE` user has `100` `IN_COLLECTION` items and `10` `SOLD` items, and attempts to change one `SOLD` item back to `IN_COLLECTION`
- **THEN** the system rejects the status change with HTTP 402 until an active slot is freed or the account upgrades

#### Scenario: CSV import stops at remaining quota
- **WHEN** a `FREE` user with `95` active items submits a mapped or raw CSV import containing `12` active rows
- **THEN** the importer creates the first `5` valid active items up to `100`, stops adding active rows beyond the cap, and reports row-level quota errors for the remaining rows (or returns HTTP 402 if `0` slots remain before import)

#### Scenario: Downgraded account retains existing items without data loss
- **WHEN** a paid account with `3` owned vaults and `250` active items reverts to `FREE`
- **THEN** all `3` vaults and `250` items remain viewable, editable, exportable, and appraisable, while creating new owned vaults or new active items is blocked with HTTP 402

#### Scenario: Shared vault enforces the vault owner's item quota
- **WHEN** a `PLUS` (`$9.99/mo`) owner shares a vault with a `FREE`-tier `EDITOR` who adds item `#105` to that shared vault
- **THEN** the item creation succeeds because the quota is evaluated against the vault owner's `PLUS` entitlement

#### Scenario: Concurrent item creations or CSV imports cannot bypass Free item cap
- **WHEN** a `FREE` user at `99` active items sends concurrent `POST /api/v1/catalog/items` or CSV import requests
- **THEN** the owner row lock serializes quota evaluation so at most `1` active item is added and excess requests return HTTP 402

### Requirement: Stripe subscription checkout, portal, and webhook lifecycle
The system SHALL enforce `event.id` idempotency, monotonic `event.created` ordering, `select_for_update` locks, `payment_status` verification, fail-closed status mapping (`paused` -> `PAUSED`), duplicate-subscription guards on `/checkout`, live Stripe sync on `clear_override`, and Stripe cancellation on `DELETE /auth/me`.

#### Scenario: User initiates Checkout and webhook activates paid tier
- **WHEN** an authenticated user creates a Checkout session for `PLUS`, `UNLIMITED`, or `DEDICATED` and Stripe delivers a valid `checkout.session.completed` webhook event
- **THEN** the system records the Stripe customer/subscription IDs, updates the user's active tier and billing period, and immediately unlocks the new vault/item limits

#### Scenario: Subscription deletion reverts user to Free tier
- **WHEN** Stripe delivers a valid `customer.subscription.deleted` webhook event for an account without an active Global Admin override
- **THEN** the system transitions the account subscription back to `FREE`

#### Scenario: Invalid Stripe webhook signature rejected
- **WHEN** `POST /api/v1/billing/webhook` receives a payload with a missing or invalid `Stripe-Signature` header
- **THEN** the system rejects the request with HTTP 400 without modifying any subscription state

#### Scenario: Duplicate, out-of-order, unpaid, or paused Stripe webhooks cannot grant free access
- **WHEN** Stripe delivers a duplicate `event.id`, an older `event.created` after cancellation, an unpaid async `checkout.session.completed`, or a `paused` subscription status
- **THEN** the webhook handler deduplicates/ignores stale events, withholds activation until `async_payment_succeeded`, and maps `paused`/unknown statuses fail-closed without granting `ACTIVE` entitlement

#### Scenario: Account deletion cancels active Stripe subscriptions before cascade
- **WHEN** an authenticated user with an active Stripe subscription calls `DELETE /api/v1/auth/me`
- **THEN** the system cancels the active Stripe subscription via `StripeClient` (returning HTTP 503 if cancellation fails) before deleting the user and schedules media cleanup `on_commit`

#### Scenario: Clearing admin override re-syncs authoritative Stripe subscription state
- **WHEN** a Global Admin sets `clear_override=true` on a user whose `ADMIN_OVERRIDE` masked an underlying canceled or `PLUS` Stripe subscription
- **THEN** the system queries `StripeClient` (or stored shadow state) to restore the true Stripe tier/status (or `FREE`) rather than leaving `DEDICATED` active

### Requirement: Dedicated server plan tracking and provisioning workflow
The system SHALL create `DedicatedServerInstance` only after verified paid `DEDICATED` webhook confirmation (or Global Admin override), validate `requested_subdomain` (RFC 1035 label, reserved denylist, unique) and `dedicated_url` (`https://`, allowed base domain), and auto-suspend instances on cancellation or downgrade.

#### Scenario: Subscribing to Dedicated tier creates provisioning record
- **WHEN** a user completes checkout or receives a `DEDICATED` tier assignment
- **THEN** the system creates a `DedicatedServerInstance` record in `REQUESTED` status (if none exists) and surfaces its live provisioning status on the user's Billing view

#### Scenario: Global Admin marks dedicated server active with URL
- **WHEN** a Global Admin updates a dedicated instance to `ACTIVE` with `dedicated_url = "https://acme.stackerstash.com"` via `PATCH /api/v1/admin/dedicated-instances/{instance_id}`
- **THEN** the user's Billing view displays the `Active` status badge and an **Open Dedicated Server** link to that URL

#### Scenario: Unpaid checkout does not inject a DedicatedServerInstance into admin queue
- **WHEN** a user initiates `POST /api/v1/billing/checkout` for `DEDICATED` without completing payment
- **THEN** no `DedicatedServerInstance` record is created until a verified paid webhook confirms the `DEDICATED` subscription

#### Scenario: Canceled or downgraded Dedicated subscription suspends instance
- **WHEN** a `DEDICATED` user's subscription is deleted, disputed, or downgraded below `DEDICATED`
- **THEN** the associated `DedicatedServerInstance.status` transitions to `SUSPENDED`
