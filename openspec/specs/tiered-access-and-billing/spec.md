# tiered-access-and-billing Specification

## Purpose
Defines Stacker Stash's four-tier SaaS entitlement matrix (`Free`, `$9.99`, `$19.99`, `$99.99`), owned-vault and active-item quota enforcement, Stripe subscription billing, Global Admin overrides, self-hosted bypass configuration, and `$99.99` Dedicated Server provisioning tracking.

## Requirements

### Requirement: Four-tier subscription entitlement catalog
The system SHALL define five plan tiers—`FREE` (`$0/mo`, `1` owned vault, `100` active items), `PLUS` (`$9.99/mo` or `$99/yr`, `10` owned vaults, unlimited items), `UNLIMITED` (`$19.99/mo` or `$199/yr`, unlimited vaults/items), `DEALER_PRO` (`$59.99/mo` or `$599/yr`, unlimited vaults/items + commercial dealer suite), and `DEDICATED` (`$99.99/mo` or `$999/yr`, dedicated server + all Dealer Pro features).

#### Scenario: New user defaults to Free tier
- **WHEN** a new user registers and authenticates
- **THEN** `GET /api/v1/billing/status` (and `/api/v1/auth/me`) reports effective tier `FREE` with `max_vaults = 1`, `max_items = 100`, and current usage counters

#### Scenario: Public plans catalog returns all four tiers
- **WHEN** a client requests `GET /api/v1/billing/plans`
- **THEN** the system returns HTTP 200 with structured monthly and annual pricing, vault limits, item limits, and feature flags for `FREE`, `PLUS`, `UNLIMITED`, `DEALER_PRO`, and `DEDICATED`

#### Scenario: Core features remain unlocked across all tiers
- **WHEN** an authenticated `FREE` user runs CSV import, BYOK Vision AI, appraisals, or shares their single vault with collaborators
- **THEN** the system allows those actions provided vault and item quotas are not exceeded

### Requirement: Owned-vault quota enforcement
When tier enforcement is active, the system SHALL cap owned vaults by active tier (`1` on `FREE`, `10` on `PLUS`, unlimited on `UNLIMITED`, `DEALER_PRO`, and `DEDICATED`), returning HTTP `402` on overflow while excluding collaborator memberships on other users' vaults.

#### Scenario: Free user blocked from creating a second owned vault
- **WHEN** a `FREE` user who already owns `1` vault calls `POST /api/v1/auth/workspaces`
- **THEN** the system rejects the request with HTTP 402 and structured code `PLAN_LIMIT_REACHED` (`limit_type: "vaults"`)

#### Scenario: Plus user can create up to ten owned vaults
- **WHEN** a `PLUS` (`$9.99/mo`) user owns `9` vaults and creates a `10`th vault, then attempts an `11`th vault
- **THEN** the `10`th vault succeeds with HTTP 201 and the `11`th vault is rejected with HTTP 402

#### Scenario: Shared collaborator memberships do not count toward owned-vault quota
- **WHEN** a `FREE` user owns `1` personal vault and accepts invitations to `3` shared vaults as `EDITOR` or `VIEWER`
- **THEN** all `3` shared vault acceptances succeed without hitting the `1`-vault ownership limit

#### Scenario: Dealer Pro user creates unlimited owned vaults
- **WHEN** a `DEALER_PRO` user owns `12` vaults and creates a `13`th vault
- **THEN** the system creates the vault with HTTP 201 without hitting a vault limit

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
The system SHALL integrate Stripe Checkout (`POST /api/v1/billing/checkout`) accepting `tier` (`PLUS`, `UNLIMITED`, `DEALER_PRO`, `DEDICATED`) and `billing_interval` (`monthly` or `annual`), Stripe Billing Portal, and signature-verified webhooks to manage subscription lifecycles.

#### Scenario: User initiates Checkout and webhook activates paid tier
- **WHEN** an authenticated user creates a Checkout session for `PLUS`, `UNLIMITED`, `DEALER_PRO`, or `DEDICATED` and Stripe delivers a valid `checkout.session.completed` webhook event
- **THEN** the system records the Stripe customer/subscription IDs, updates the user's active tier and billing interval, and immediately unlocks the new vault/item limits

#### Scenario: User initiates annual Dealer Pro Checkout
- **WHEN** an authenticated user calls `POST /api/v1/billing/checkout` with `tier = "DEALER_PRO"` and `billing_interval = "annual"`
- **THEN** the system creates a Stripe Checkout session using the `$599/yr` Price ID and activates `DEALER_PRO` upon valid `checkout.session.completed` webhook delivery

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

### Requirement: Self-hosted tier enforcement toggle and Global Admin overrides
The system SHALL provide a configuration flag (`BILLING_ENFORCE_TIERS`) to bypass quota paywalls on self-hosted instances and allow Global Admins to inspect user usage/tiers and assign or clear manual tier overrides.

#### Scenario: Self-hosted deployment disables quota paywalls
- **WHEN** `BILLING_ENFORCE_TIERS` is configured to `false`
- **THEN** `/api/v1/billing/status` reports `enforce_tiers: false` and users may create unlimited vaults and items without a Stripe subscription

#### Scenario: Global Admin assigns or clears a user tier override
- **WHEN** a Global Admin updates a collector's subscription tier to `UNLIMITED` or `DEDICATED` via `PATCH /api/v1/admin/users/{user_id}/subscription`
- **THEN** the system applies the override immediately (`source = ADMIN_OVERRIDE`) and preserves it across unrelated webhook events until cleared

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

### Requirement: Tiered pricing, billing dashboard, and quota-limit UX
The frontend SHALL display all five tiers with a Monthly / Annual (`Save 2 months`) toggle on the Marketing page and Settings Billing card, render current tier/interval/usage, and surface an upgrade prompt when an API action returns HTTP `402`.

#### Scenario: Marketing page displays four-tier pricing grid
- **WHEN** a visitor views the `#tiers` section of the Marketing page
- **THEN** all five tiers (`Free`, `$9.99/mo` Plus, `$19.99/mo` Unlimited, `$59.99/mo` Dealer Pro, and `$99.99/mo` Dedicated Servers) are presented with accurate vault and item entitlements

#### Scenario: Marketing page toggles between Monthly and Annual pricing
- **WHEN** a visitor switches the `#tiers` billing toggle to **Annual**
- **THEN** the pricing cards update to display `$99/yr` (Plus), `$199/yr` (Unlimited), `$599/yr` (Dealer Pro), and `$999/yr` (Dedicated)

#### Scenario: Settings Billing card shows live usage and upgrade actions
- **WHEN** a signed-in user opens Settings while `enforce_tiers` is `true`
- **THEN** the Plan & Billing section shows their current tier, billing interval, owned vaults used vs. limit, active items used vs. limit, and buttons to upgrade via Stripe Checkout or open the Billing Portal

#### Scenario: Quota limit HTTP 402 triggers upgrade prompt
- **WHEN** a user hits the `1`-vault or `100`-item cap during vault creation, Scan/Add save, or CSV import
- **THEN** the UI presents a clear message explaining the tier cap alongside a direct link/action to upgrade in Settings Billing

#### Scenario: Free user sees accurate tier and can upgrade via native IAP
- **WHEN** a `FREE`-tier user opens `SettingsScreen` on iOS or Android and taps Upgrade
- **THEN** the badge displays `Free` with live quota usage, and the client presents StoreKit 2 or Google Play Billing products (not external Stripe Checkout) for configured `com.stackerstash.*.monthly` SKUs

#### Scenario: Successful purchase verifies and refreshes entitlements
- **WHEN** a native purchase completes for a known product ID
- **THEN** the mobile client posts `POST /billing/iap/verify` with `platform`, `product_id`, `transaction_id`, and receipt/JWS or purchase token, and Settings reflects the updated tier and quotas

#### Scenario: Restore Purchases syncs store entitlements
- **WHEN** a user taps Restore App Store / Play Purchases
- **THEN** the client runs the platform restore API, verifies recovered transactions with the backend, and updates displayed entitlements (it MUST NOT only refetch billing status without contacting the store)

#### Scenario: Native IAP purchase or renewal updates backend entitlement
- **WHEN** Apple App Store Server Notifications v2 or Google Play RTDN delivers a signed subscription event
- **THEN** the backend verifies the cryptographic signature (when enforcement secrets are configured) and updates `AccountSubscription` tier and `max_vaults`/`max_items` entitlements

### Requirement: Dealer Pro commercial feature gating
When `BILLING_ENFORCE_TIERS` is enabled, the system SHALL require `DEALER_PRO` or `DEDICATED` for commercial dealer capabilities (Buy Desk, Consignment/Memo ledgers, Customer CRM, Thermal Label Studio, Offline POS, Live API Sync), returning HTTP `402` (`PLAN_LIMIT_REACHED`) to lower tiers.

#### Scenario: Unlimited user blocked from Dealer Buy Desk intake
- **WHEN** an `UNLIMITED` user attempts `POST /api/v1/dealer/buy-tickets/` while tier enforcement is active
- **THEN** the system rejects the request with HTTP `402` and `required_tier: "DEALER_PRO"`
