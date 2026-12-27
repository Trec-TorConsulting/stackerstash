# Spec Delta

## ADDED Requirements

### Requirement: Deterministic confidence gate, structured telemetry, and BYOK escalation guardrail
Local and server identification pipelines SHALL short-circuit before Vision AI / BYOK ONLY when `local_confidence >= 0.88` AND category identity fields are resolved, SHALL return `{ gate_decision, local_confidence, escalation_reasons[] }`, SHALL gate `OCR_TEXT` returns on `ai_confidence >= 0.70`, SHALL offer a one-tap `"Escalate to Vision AI anyway"` override, and SHALL support an optional BYOK pre-escalation guardrail via `allow_ai_escalation`.

#### Scenario: Low-confidence static match escalates instead of blocking Vision AI
- **WHEN** `match_static_reference()` returns a partial keyword match with `confidence = 0.62` or missing `year`
- **THEN** the gate does NOT short-circuit as `LOCAL_PASS`; it returns `escalation_reasons` including `"LOW_CONFIDENCE"` / `"MISSING_YEAR"` and escalates (or returns `DEFERRED_OFFLINE` when `allow_ai_escalation = false`)

#### Scenario: User forces Vision AI override on a local pass
- **WHEN** a user taps `"Escalate to Vision AI anyway"` after a `LOCAL_PASS`
- **THEN** the client resubmits with `force_vision_ai = true`, recording `escalation_reasons = ["USER_FORCED_AI"]` and running Vision AI

#### Scenario: BYOK confirmation guardrail prevents unexpected paid calls
- **WHEN** a workspace enables `"Ask before paid BYOK Vision escalation"` and local matching falls below `0.88`
- **THEN** the request pauses with `gate_decision = DEFERRED_OFFLINE` and `escalation_reasons`, prompting the user before invoking a paid BYOK Vision model
