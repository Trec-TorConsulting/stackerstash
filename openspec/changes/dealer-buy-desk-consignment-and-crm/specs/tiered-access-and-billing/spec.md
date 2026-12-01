# Spec Delta: tiered-access-and-billing

## Purpose

Extends billing to a five-tier ladder with Annual Billing and commercial Dealer Pro gating. This delta is the **canonical** definition of `DEALER_PRO` and `billing_interval` for all dependent dealer changes.

## MODIFIED Requirements

### Requirement: Four-tier subscription entitlement catalog
The system SHALL define five plan tiers on `PlanTier`—`FREE` (`$0/mo`, `1` owned vault, `100` active items), `PLUS` (`$9.99/mo` or `$99/yr`, `10` owned vaults, unlimited items), `UNLIMITED` (`$19.99/mo` or `$199/yr`, unlimited vaults/items), `DEALER_PRO` (`$59.99/mo` or `$599/yr`, unlimited vaults/items + commercial dealer suite), and `DEDICATED` (`$99.99/mo` or `$999/yr`, dedicated server + all Dealer Pro features)—defaulting new accounts to `FREE` and keeping CSV import, BYOK AI, and Shared Vaults available across collector tiers.

#### Scenario: New user defaults to Free tier
- **WHEN** a new user registers and authenticates
- **THEN** `GET /api/v1/billing/status` (and `/api/v1/auth/me`) reports effective tier `FREE` with `max_vaults = 1`, `max_items = 100`, and current usage counters

#### Scenario: Public plans catalog returns all four tiers
- **WHEN** a client requests `GET /api/v1/billing/plans`
- **THEN** the system returns HTTP 200 with structured monthly and annual pricing, vault/item limits, dedicated-server flags, and feature flags (including `dealer_suite`) for `FREE`, `PLUS`, `UNLIMITED`, `DEALER_PRO`, and `DEDICATED`

#### Scenario: Public plans catalog returns all five tiers with intervals
- **WHEN** a client requests `GET /api/v1/billing/plans` and inspects paid plan entries
- **THEN** each of `PLUS`, `UNLIMITED`, `DEALER_PRO`, and `DEDICATED` includes both `monthly` and `annual` price displays (`$99/yr`, `$199/yr`, `$599/yr`, `$999/yr`)

#### Scenario: Core features remain unlocked across all tiers
- **WHEN** an authenticated `FREE` user runs CSV import, BYOK Vision AI, appraisals, or shares their single vault with collaborators
- **THEN** the system allows those actions provided vault and item quotas are not exceeded

#### Scenario: Core collector features remain unlocked across Free
- **WHEN** an authenticated `FREE` user stays on a `PERSONAL` workspace and uses Scan/Add, appraisals, and shared-vault invites within quota
- **THEN** the system does not require `DEALER_PRO` for those collector actions

### Requirement: Owned-vault quota enforcement
When tier enforcement is active, the system SHALL cap owned vaults by active tier (`1` on `FREE`, `10` on `PLUS`, unlimited on `UNLIMITED`, `DEALER_PRO`, and `DEDICATED`), returning HTTP `402` on overflow while excluding collaborator memberships on other users' vaults. Shop and personal owned vaults both count toward the owned-vault quota.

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

### Requirement: Stripe subscription checkout, portal, and webhook lifecycle
The system SHALL integrate Stripe Checkout (`POST /api/v1/billing/checkout`) accepting `tier` (`PLUS`, `UNLIMITED`, `DEALER_PRO`, `DEDICATED`) and `billing_interval` (`monthly` or `annual`), Stripe Customer Billing Portal (`POST /api/v1/billing/portal`), and signature-verified webhooks (`POST /api/v1/billing/webhook`) that persist both tier and billing interval on `AccountSubscription`.

#### Scenario: User initiates Checkout and webhook activates paid tier
- **WHEN** an authenticated user creates a Checkout session for `PLUS`, `UNLIMITED`, `DEALER_PRO`, or `DEDICATED` and Stripe delivers a valid `checkout.session.completed` webhook event
- **THEN** the system records the Stripe customer/subscription IDs, updates the user's active tier and billing interval, and immediately unlocks the new vault/item limits

#### Scenario: User initiates annual Dealer Pro Checkout
- **WHEN** an authenticated user calls `POST /api/v1/billing/checkout` with `tier = "DEALER_PRO"` and `billing_interval = "annual"`
- **THEN** the system creates a Stripe Checkout session using the `$599/yr` Price ID and, on valid `checkout.session.completed`, activates `DEALER_PRO` with `billing_interval = annual`

#### Scenario: Subscription deletion reverts user to Free tier
- **WHEN** Stripe delivers a valid `customer.subscription.deleted` webhook event for an account without an active Global Admin override
- **THEN** the system transitions the account subscription back to `FREE` with `billing_interval = monthly`

#### Scenario: Invalid Stripe webhook signature rejected
- **WHEN** `POST /api/v1/billing/webhook` receives a payload with a missing or invalid `Stripe-Signature` header
- **THEN** the system rejects the request with HTTP 400 without modifying any subscription state

### Requirement: Tiered pricing, billing dashboard, and quota-limit UX
The frontend SHALL display all five tiers with a Monthly / Annual (`Save 2 months`) toggle on the Marketing page and Settings Billing card, render current tier/interval/usage, dedicated instance status, and Stripe upgrade/manage controls, and surface an upgrade prompt when an API action returns HTTP `402`.

#### Scenario: Marketing page displays four-tier pricing grid
- **WHEN** a visitor views the `#tiers` section of the Marketing page
- **THEN** all five tiers (`Free`, Plus, Unlimited, Dealer Pro, Dedicated) are presented with accurate vault and item entitlements (Dealer Pro called out for shop owners)

#### Scenario: Marketing page displays five-tier pricing grid
- **WHEN** a visitor compares paid cards on `#tiers`
- **THEN** Dealer Pro shows `$59.99/mo` (or `$599/yr` when Annual is selected) between Unlimited and Dedicated

#### Scenario: Marketing page toggles between Monthly and Annual pricing
- **WHEN** a visitor switches the `#tiers` billing toggle to **Annual**
- **THEN** the pricing cards update to `$99/yr` (Plus), `$199/yr` (Unlimited), `$599/yr` (Dealer Pro), and `$999/yr` (Dedicated)

#### Scenario: Settings Billing card shows live usage and upgrade actions
- **WHEN** a signed-in user opens Settings while `enforce_tiers` is `true`
- **THEN** the Plan & Billing section shows their current tier, billing interval, owned vaults used vs. limit, active items used vs. limit, and buttons to upgrade via Stripe Checkout or open the Billing Portal

#### Scenario: Quota limit HTTP 402 triggers upgrade prompt
- **WHEN** a user hits the `1`-vault or `100`-item cap during vault creation, Scan/Add save, or CSV import
- **THEN** the UI presents a clear message explaining the tier cap alongside a direct link/action to upgrade in Settings Billing

## ADDED Requirements

### Requirement: Dealer Pro commercial feature gating
When `BILLING_ENFORCE_TIERS` is enabled, the system SHALL require effective tier `DEALER_PRO` or `DEDICATED` for commercial dealer suite capabilities (Buy Desk, Consignment/Memo ledgers, Customer CRM, and—once implemented—Thermal Label Studio, Offline POS, live channel API sync), returning HTTP `402` (`PLAN_LIMIT_REACHED`, `required_tier: "DEALER_PRO"`) to lower tiers.

#### Scenario: Unlimited user blocked from Dealer Buy Desk intake
- **WHEN** an `UNLIMITED` user attempts `POST /api/v1/dealer/buy-tickets/` while tier enforcement is active
- **THEN** the system rejects the request with HTTP `402` and `required_tier: "DEALER_PRO"`

#### Scenario: Dedicated inherits Dealer Pro suite
- **WHEN** a `DEDICATED` user on a `SHOP` workspace calls a dealer-suite endpoint
- **THEN** the system allows the request (subject to RBAC and shop-workspace rules) without requiring a separate Dealer Pro subscription
