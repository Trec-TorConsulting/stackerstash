# Spec Delta

## MODIFIED Requirements

### Requirement: Monthly platform vision allowance by tier
When tier enforcement is on, the owner's UTC-month platform vision allowance SHALL be 10, 100, 500, 2000, and 5000 for Free, Plus, Unlimited, Dealer Pro, and Dedicated. This allowance SHALL meter **only** cloud Platform Gemini (`PLATFORM_GEMINI`) calls (last-resort Stage 2A identification and platform AI appraisal); local visual embedding resolutions (`VISUAL_EMBEDDING`) and self-hosted platform Ollama completions (`PLATFORM_OLLAMA`) SHALL NOT consume allowance units. Billing status SHALL report limit, used, and reset time when the platform Gemini key is set. Editors spend the vault owner's allowance. Self-host mode SHALL not enforce the meter.

#### Scenario: Plus owner has a 100-unit allowance
- **WHEN** a Plus owner requests billing status while the platform key is configured
- **THEN** `platform_vision_limit` is 100

#### Scenario: Editor on a shared vault spends the owner's allowance
- **WHEN** an editor of a shared vault completes a metered `PLATFORM_GEMINI` identification
- **THEN** the unit is charged to the vault owner's monthly allowance, not a separate editor counter

#### Scenario: Self-hosted status does not enforce the meter
- **WHEN** `BILLING_ENFORCE_TIERS` is false
- **THEN** billing status reports platform vision enforcement off and platform calls are not rejected for quota

#### Scenario: Stage 2B and Stage 2C resolutions preserve full monthly allowance
- **WHEN** a Free owner with no vision BYOK resolves items via `VISUAL_EMBEDDING` (Stage 2B) or `PLATFORM_OLLAMA` (Stage 2C) while `PLATFORM_GEMINI_API_KEY` is also configured
- **THEN** `platform_vision_used` remains `0` and all `10` monthly cloud platform scans remain available
