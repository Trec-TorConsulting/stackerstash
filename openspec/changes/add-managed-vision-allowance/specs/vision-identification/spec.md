# Spec Delta

## ADDED Requirements

### Requirement: Platform Gemini allowance when the vault has no vision key
With no usable vision BYOK credential, identification and AI appraisal SHALL use server-only platform Gemini (with the static instruction prefix) when that key is set and allowance remains. BYOK, `CERT_LOOKUP`, cache hits, `ai_gate` skips, and provider errors SHALL NOT consume allowance. A missing key SHALL fail closed. Self-host mode SHALL NOT meter calls. The key SHALL NOT leak to responses or logs.

#### Scenario: Free user without a key gets a platform identification
- **WHEN** a Free owner with no vision BYOK and remaining allowance identifies a photo while `PLATFORM_GEMINI_API_KEY` is set
- **THEN** the system calls platform Gemini with the static instruction prefix, returns candidates, and decrements the remaining allowance by one

#### Scenario: Any saved vision BYOK key bypasses the meter
- **WHEN** the vault has a Gemini, OpenAI, Anthropic, Groq, OpenRouter, or Ollama BYOK credential and the user identifies a photo
- **THEN** the system uses the BYOK cascade and the platform allowance is unchanged

#### Scenario: Cert lookup, cache hits, and gate-skipped appraisals do not burn a unit
- **WHEN** identification finishes via `CERT_LOOKUP` or cache, or appraisal is skipped by `ai_gate` or served from `appraisal-result-cache`
- **THEN** no platform Gemini call is made and the owner's platform allowance is unchanged

#### Scenario: Provider failure does not burn a unit
- **WHEN** platform Gemini returns HTTP 429 or the call times out
- **THEN** the allowance is unchanged and the client receives the existing sanitized provider error

#### Scenario: Missing platform key does not fake a match
- **WHEN** the vault has no vision BYOK and `PLATFORM_GEMINI_API_KEY` is empty
- **THEN** identification does not return platform-Gemini candidates and local OCR, `CERT_LOOKUP`, or manual entry remains available

### Requirement: Exhausted platform allowance is a plan limit
When the owner has used the monthly allowance, a platform identification or platform AI appraisal SHALL fail with HTTP 402 and code `PLATFORM_VISION_QUOTA`, including `current_usage`, `limit`, and the UTC reset time. The item SHALL NOT be blocked from manual save. The scan UI SHALL show remaining allowance before the user spends a scan when the platform path will be used.

#### Scenario: Eleventh Free platform scan in the same month
- **WHEN** a Free owner has already recorded 10 successful platform units in the current UTC month and starts another platform identification
- **THEN** the API returns HTTP 402 `PLATFORM_VISION_QUOTA` and does not call Gemini

#### Scenario: Allowance resets the next month
- **WHEN** the UTC month rolls over
- **THEN** the owner's consumed platform units for the new month start at zero
