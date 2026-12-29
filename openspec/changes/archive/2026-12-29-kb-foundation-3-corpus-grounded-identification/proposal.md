# Proposal: Corpus-grounded identification and fallback telemetry

## Why

Identification and appraisal prompts still ask AI for weight, purity, mintage and composition, and they embed static facts that drift from the corpus. Corpus context is at most three hint lines, and nothing records which missing facts send scans to AI.

## What Changes

- Have AI return observations and choose among retrieved corpus candidates.
- Retrieve candidates by legend, date, denomination, issuer and visual similarity.
- **BREAKING** Fill catalog facts only from the corpus or authoritative catalog providers, and stop asking AI to infer them.
- Remove embedded static facts from prompts.
- Record why each scan or appraisal used AI and rank the missing coverage.

## Capabilities

### New Capabilities

- `corpus-grounded-identification`: Division of work between AI observation and corpus facts

### Modified Capabilities

- `multi-source-appraisal-engine`: Stop using AI to fill catalog facts
- `numismatic-specs-enrichment`: Remove AI inference from spec enrichment
- `item-reference-hydration`: Exclude AI inference of catalog facts
- `vision-identification`: Replace hint injection with candidate grounding

## Impact

- `vision/services.py`, `vision/confidence_gate.py`, `vision/identify_merge.py`, `valuation/ai_gate.py`, `valuation/services.py`, a new retrieval module and telemetry model, scan review on web and mobile.

## Dependencies

- Requires `kb-foundation-1-canonical-corpus`. Benefits from `kb-foundation-4-visual-reference-index` but works without it.
