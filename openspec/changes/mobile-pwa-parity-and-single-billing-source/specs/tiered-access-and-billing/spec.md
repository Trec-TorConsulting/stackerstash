## ADDED Requirements

### Requirement: Single active paid billing source per account
The system SHALL allow at most one active paid billing rail per user account among `STRIPE`, `APPLE_IAP`, and `GOOGLE_PLAY`. `ADMIN_OVERRIDE` and `DEFAULT`/`FREE` remain outside this exclusivity lock. Attempting to activate a second paid rail MUST fail closed without changing entitlements.

#### Scenario: Stripe Checkout blocked while Apple IAP is active
- **WHEN** a user with `source = APPLE_IAP` and paid `ACTIVE`/`TRIALING` status calls `POST /api/v1/billing/checkout`
- **THEN** the system returns HTTP `409` with a structured conflict code indicating the locked rail is Apple IAP and does not create a Stripe Checkout session

#### Scenario: Stripe Checkout blocked while Google Play is active
- **WHEN** a user with `source = GOOGLE_PLAY` and paid `ACTIVE`/`TRIALING` status calls `POST /api/v1/billing/checkout`
- **THEN** the system returns HTTP `409` with a structured conflict code indicating the locked rail is Google Play and does not create a Stripe Checkout session

#### Scenario: IAP verify blocked while Stripe subscription is active
- **WHEN** a user with `source = STRIPE` and paid `ACTIVE`/`TRIALING` status (or a non-empty active `stripe_subscription_id`) calls `POST /api/v1/billing/iap/verify`
- **THEN** the system returns HTTP `409` with a structured conflict code indicating the locked rail is Stripe, does not overwrite `tier`/`source`, and does not store a new `iap_transaction_id`

#### Scenario: Cross-store IAP blocked while the other store rail is active
- **WHEN** a user with active `APPLE_IAP` calls `POST /api/v1/billing/iap/verify` with `platform = android` (or active `GOOGLE_PLAY` with `platform = ios`)
- **THEN** the system returns HTTP `409` naming the locked rail and leaves the existing entitlement unchanged

#### Scenario: Same-rail renewals and restores remain allowed
- **WHEN** a user with active `APPLE_IAP` (or `GOOGLE_PLAY` / `STRIPE`) renews, restores, or re-verifies on the same rail
- **THEN** the system accepts the same-rail lifecycle update and keeps a single paid source

#### Scenario: Billing status exposes the locked rail
- **WHEN** an authenticated client calls `GET /api/v1/billing/status`
- **THEN** the response includes the authoritative `source`, whether checkout/IAP purchase actions are allowed, and guidance fields sufficient for clients to explain how to manage or cancel on the locked rail

#### Scenario: Admin override still supersedes paid rails
- **WHEN** a Global Admin applies `ADMIN_OVERRIDE` while Stripe or IAP records exist
- **THEN** effective entitlements follow the override without creating a second consumer-facing paid rail, and clearing the override re-syncs the single underlying paid rail (or `FREE`)

### Requirement: Production-grade IAP verification and store lifecycle webhooks
When `BILLING_ENFORCE_TIERS` is enabled, the system SHALL cryptographically verify Apple and Google purchases before granting paid tiers, process App Store Server Notifications v2 and Google Play RTDN to renew/revoke entitlements, and refuse fail-open verification that trusts client-supplied tokens alone.

#### Scenario: Enforce tiers rejects unverifiable Apple receipts
- **WHEN** `BILLING_ENFORCE_TIERS` is true and Apple verification secrets/keys are missing or the receipt/JWS fails validation
- **THEN** `POST /api/v1/billing/iap/verify` returns HTTP `402` or `503` as appropriate and does not activate a paid tier

#### Scenario: Enforce tiers rejects unverifiable Google purchases
- **WHEN** `BILLING_ENFORCE_TIERS` is true and Google Play Developer API credentials are missing or the purchase token is invalid
- **THEN** `POST /api/v1/billing/iap/verify` returns HTTP `402` or `503` as appropriate and does not activate a paid tier

#### Scenario: Apple ASN v2 renews and revokes entitlements
- **WHEN** a valid App Store Server Notification v2 reports renewal, expiration, refund, or revocation for a known `iap_transaction_id` / original transaction
- **THEN** the backend updates `AccountSubscription` tier/status/`source` accordingly (including return to `FREE`/`DEFAULT` on terminal cancel) without enabling a second paid rail

#### Scenario: Google RTDN renews and revokes entitlements
- **WHEN** a valid Google Play RTDN Pub/Sub message reports renewal, cancel, or revoke for a known purchase token
- **THEN** the backend updates `AccountSubscription` tier/status/`source` accordingly without enabling a second paid rail

#### Scenario: Idempotent IAP verify
- **WHEN** the same valid `transaction_id` / purchase token is verified twice for the same user and product
- **THEN** the second call returns success with unchanged entitlement state and does not duplicate audit noise beyond an idempotent verify record

## MODIFIED Requirements

### Requirement: Stripe subscription checkout, portal, and webhook lifecycle
The system SHALL integrate Stripe Checkout (`POST /api/v1/billing/checkout`) accepting `tier` (`PLUS`, `UNLIMITED`, `DEALER_PRO`, `DEDICATED`) and `billing_interval` (`monthly` or `annual`), Stripe Billing Portal, and signature-verified webhooks to manage subscription lifecycles. Checkout and Portal activation MUST respect single paid-rail exclusivity: an active Apple/Google IAP entitlement blocks new Stripe Checkout; an active Stripe subscription continues to block a second Stripe Checkout in favor of the Billing Portal.

#### Scenario: User initiates Checkout and webhook activates paid tier
- **WHEN** an authenticated user with no active paid IAP rail creates a Checkout session for `PLUS`, `UNLIMITED`, `DEALER_PRO`, or `DEDICATED` and Stripe delivers a valid `checkout.session.completed` webhook event
- **THEN** the system records the Stripe customer/subscription IDs, sets `source = STRIPE`, updates the user's active tier and billing interval, and immediately unlocks the new vault/item limits

#### Scenario: User initiates annual Dealer Pro Checkout
- **WHEN** an authenticated user calls `POST /api/v1/billing/checkout` with `tier = "DEALER_PRO"` and `billing_interval = "annual"` and no active IAP rail
- **THEN** the system creates a Stripe Checkout session using the `$599/yr` Price ID and activates `DEALER_PRO` upon valid `checkout.session.completed` webhook delivery

#### Scenario: Checkout refused when IAP rail already active
- **WHEN** an authenticated user with active `APPLE_IAP` or `GOOGLE_PLAY` calls `POST /api/v1/billing/checkout`
- **THEN** the system returns HTTP `409` and does not create a Stripe session

#### Scenario: Subscription deletion reverts user to Free tier
- **WHEN** Stripe delivers a valid `customer.subscription.deleted` webhook event for an account without an active Global Admin override and without a superseding active IAP rail
- **THEN** the system transitions the account subscription back to `FREE` with `source = DEFAULT`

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

### Requirement: Tiered pricing, billing dashboard, and quota-limit UX
The frontend and native clients SHALL display all five tiers with interval/pricing where applicable, render current tier/source/usage, surface upgrade prompts on HTTP `402`, and enforce single-rail UX: web purchases use Stripe only when the locked rail allows it; native purchases use StoreKit/Play only when the locked rail allows it; the other rail shows manage/cancel guidance instead of a second checkout.

#### Scenario: Marketing page displays four-tier pricing grid
- **WHEN** a visitor views the `#tiers` section of the Marketing page
- **THEN** all five tiers (`Free`, `$9.99/mo` Plus, `$19.99/mo` Unlimited, `$59.99/mo` Dealer Pro, and `$99.99/mo` Dedicated Servers) are presented with accurate vault and item entitlements

#### Scenario: Marketing page toggles between Monthly and Annual pricing
- **WHEN** a visitor switches the `#tiers` billing toggle to **Annual**
- **THEN** the pricing cards update to display `$99/yr` (Plus), `$199/yr` (Unlimited), `$599/yr` (Dealer Pro), and `$999/yr` (Dedicated)

#### Scenario: Settings Billing card shows live usage and upgrade actions
- **WHEN** a signed-in user opens Settings while `enforce_tiers` is `true` and `source` is `DEFAULT` or `STRIPE`
- **THEN** the Plan & Billing section shows their current tier, billing interval, owned vaults used vs. limit, active items used vs. limit, and buttons to upgrade via Stripe Checkout or open the Billing Portal when Stripe is allowed

#### Scenario: PWA blocks Stripe upgrade when IAP is locked
- **WHEN** a signed-in PWA user with `source = APPLE_IAP` or `GOOGLE_PLAY` opens Settings Billing
- **THEN** the UI shows the active store rail, disables Stripe Checkout, and explains that billing must be managed or canceled in the App Store / Play Store for that account

#### Scenario: Quota limit HTTP 402 triggers upgrade prompt
- **WHEN** a user hits the `1`-vault or `100`-item cap during vault creation, Scan/Add save, or CSV import
- **THEN** the UI presents a clear message explaining the tier cap alongside a direct link/action to upgrade in Settings Billing on the allowed rail

#### Scenario: Free user sees accurate tier and can upgrade via native IAP
- **WHEN** a `FREE`-tier user with no locked paid rail opens `SettingsScreen` on iOS or Android and taps Upgrade
- **THEN** the badge displays `Free` with live quota usage, and the client presents StoreKit 2 or Google Play Billing products (not external Stripe Checkout) for configured `com.stackerstash.*.monthly` SKUs

#### Scenario: Successful purchase verifies and refreshes entitlements
- **WHEN** a native purchase completes for a known product ID and no conflicting Stripe rail exists
- **THEN** the mobile client posts `POST /billing/iap/verify` with `platform`, `product_id`, `transaction_id`, and receipt/JWS or purchase token, and Settings reflects the updated tier, `source`, and quotas

#### Scenario: Native upgrade blocked when Stripe is locked
- **WHEN** a native user with active `STRIPE` taps Upgrade or completes a store sheet that posts verify
- **THEN** the client shows the Stripe-locked messaging (Manage on web / Billing Portal) and does not treat a `409` verify as a successful upgrade

#### Scenario: Restore Purchases syncs store entitlements
- **WHEN** a user taps Restore App Store / Play Purchases and no conflicting Stripe rail is active
- **THEN** the client runs the platform restore API, verifies recovered transactions with the backend, and updates displayed entitlements (it MUST NOT only refetch billing status without contacting the store)

#### Scenario: Native IAP purchase or renewal updates backend entitlement
- **WHEN** Apple App Store Server Notifications v2 or Google Play RTDN delivers a signed subscription event for an account whose locked rail is that store (or FREE)
- **THEN** the backend verifies the cryptographic signature (when enforcement secrets are configured) and updates `AccountSubscription` tier and entitlements without activating Stripe in parallel
