# Spec Delta

## ADDED Requirements

### Requirement: Selected paid plan continues into Checkout after verification
A paid plan chosen at registration SHALL start monthly Stripe Checkout only after the email is verified and no other paid rail is active. An unverified user SHALL NOT start Checkout. HTTP 409 SHALL be shown as a rail conflict. The selected plan SHALL survive the verification return.

#### Scenario: Verified new user from the Plus CTA reaches Stripe
- **WHEN** a user who registered from `/register?plan=plus` opens the app with a verified email and no paid rail
- **THEN** the app creates a Plus monthly Checkout session and sends the browser to Stripe

#### Scenario: Unverified user does not start Checkout
- **WHEN** the same plan query is present and `email_verified` is false
- **THEN** the app shows the verification prompt and does not call `POST /api/v1/billing/checkout`

#### Scenario: Active IAP rail does not start a second Checkout
- **WHEN** Checkout returns HTTP 409 because Apple or Google is the locked rail
- **THEN** the app explains the conflict and leaves the current tier unchanged
