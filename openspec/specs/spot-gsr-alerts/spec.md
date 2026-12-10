# spot-gsr-alerts Specification

## Purpose
Defines metal spot/GSR alert rules, push/email notifications, and related dashboard controls for price-threshold monitoring.

## Requirements

### Requirement: Spot, GSR, and portfolio threshold alert rules
The system SHALL allow authenticated vault members to create, edit, pause, and delete alert rules for `XAU`, `XAG`, `XPT`, `XPD`, `XCU` spot prices, `GSR`, and total portfolio value using `GT`, `LT`, `CROSSES_ABOVE`, or `CROSSES_BELOW` operators in their chosen currency.

#### Scenario: Creating a GSR rebalance alert rule
- **WHEN** a user creates an alert rule for `GSR` `CROSSES_ABOVE` `85.0` with Email and Web Push enabled
- **THEN** the system persists the active rule and evaluates it on each background spot refresh

### Requirement: Background evaluation with cooldown suppression
The system SHALL evaluate active alert rules asynchronously after each `SpotPriceSnapshot` update and suppress duplicate notifications until the rule's configured `cooldown_minutes` elapses.

#### Scenario: Alert fires once and respects cooldown
- **WHEN** Silver (`XAG`) crosses below `$28.00` and triggers an alert with a 360-minute cooldown, and the next 5-minute spot poll remains at `$27.90`
- **THEN** the system dispatches the notification on the first crossing and suppresses repeat sends until the cooldown expires

### Requirement: Multi-channel alert delivery and SSRF-safe webhooks
The system SHALL dispatch triggered alerts via PWA Web Push (VAPID), transactional Email, and HTTPS Webhooks, rejecting private or link-local webhook targets to prevent SSRF.

#### Scenario: Webhook alert rejects internal network address
- **WHEN** a user attempts to save a webhook alert targeting `http://169.254.169.254/latest` or `http://127.0.0.1`
- **THEN** the API rejects the rule with HTTP 400 validation error

### Requirement: Tier-gated alert quotas
The system SHALL allow Free tier workspaces up to 2 active alert rules (Push/Email) and unlock unlimited alert rules plus Webhook delivery on Plus, Unlimited, and self-hosted unmetered workspaces.

#### Scenario: Free tier user exceeds 2 active alerts
- **WHEN** a Free tier user with 2 active alerts attempts to create a 3rd active alert rule
- **THEN** the API returns HTTP 402/403 with an upgrade prompt unless `BILLING_ENFORCE_TIERS=false`

### Requirement: Native push delivery
The system SHALL register an Expo push token for a signed-in device that grants permission and SHALL deliver spot, GSR, portfolio, and want-list alerts to that user's enabled devices in addition to email and web push. Logout and account deletion SHALL remove the token. A denied permission SHALL leave email and web push working.

#### Scenario: Enabled device receives a spot alert
- **WHEN** a spot rule fires for a user who has an enabled native push token
- **THEN** the system submits a push for that token and still applies the rule cooldown

#### Scenario: Logout drops the device token
- **WHEN** the user signs out on that device
- **THEN** the stored push token for that device is deleted and later alerts are not sent to it

#### Scenario: Denied permission does not remove email
- **WHEN** the user denies the OS notification prompt
- **THEN** native push stays off and email delivery for the rule is unchanged
