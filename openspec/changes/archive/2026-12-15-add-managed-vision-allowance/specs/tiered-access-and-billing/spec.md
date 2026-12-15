# Spec Delta

## ADDED Requirements

### Requirement: Monthly platform vision allowance by tier
When tier enforcement is on, the owner's UTC-month platform vision allowance SHALL be 10, 100, 500, 2000, and 5000 for Free, Plus, Unlimited, Dealer Pro, and Dedicated. Billing status SHALL report limit, used, and reset time when the platform key is set. Editors spend the vault owner's allowance. Self-host mode SHALL not enforce the meter.

#### Scenario: Plus owner has a 100-unit allowance
- **WHEN** a Plus owner requests billing status while the platform key is configured
- **THEN** `platform_vision_limit` is 100

#### Scenario: Editor on a shared vault spends the owner's allowance
- **WHEN** an editor of a shared vault completes a platform identification
- **THEN** the unit is charged to the vault owner's monthly allowance, not a separate editor counter

#### Scenario: Self-hosted status does not enforce the meter
- **WHEN** `BILLING_ENFORCE_TIERS` is false
- **THEN** billing status reports platform vision enforcement off and platform calls are not rejected for quota
