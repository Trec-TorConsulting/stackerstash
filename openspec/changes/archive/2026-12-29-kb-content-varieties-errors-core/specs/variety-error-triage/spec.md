# Spec Delta

## MODIFIED Requirements

### Requirement: Interactive PMD vs. Mint Error triage decision tree
The system SHALL provide an offline-capable, step-by-step PMD vs. Mint Error triage decision tree grounded in standardized planchet, striking, die-error, and post-mint-damage taxonomy inside both Scan & Add and Item Detail flows on Web and Mobile.

#### Scenario: Beginner triages machine doubling as PMD
- **WHEN** a user selects "Flat, shelf-like doubling affecting the mint mark" in the triage wizard
- **THEN** the wizard classifies the result as a mint-made oddity of type `MACHINE_DOUBLING` with `attribution_status = PMD_RULED_OUT`, and offers a one-tap action to save those indexed fields onto the item

#### Scenario: Collector confirms a true die variety
- **WHEN** a user completes the triage tree indicating rounded, raised doubling on primary design devices and selects a matching catalog code (e.g., `FS-101`)
- **THEN** the wizard sets `attribution_status = CONFIRMED`, `error_classification = DIE_VARIETY`, `pmd_type = NONE`, and records `USER` provenance so future automated hydration does not overwrite the selection
