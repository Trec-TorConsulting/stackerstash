# Spec Delta

## ADDED Requirements

### Requirement: Learned checklists are proposed for review
When a global learning entry meets confidence and reuse thresholds, the system SHALL propose it to the review queue without vault or user data. It SHALL enter static data only after acceptance.

#### Scenario: Proposed
- **WHEN** a frequently reused checklist passes validation
- **THEN** a proposal appears in the review queue and static data is unchanged

#### Scenario: Low confidence
- **WHEN** an entry is below the threshold
- **THEN** nothing is proposed

## REMOVED Requirements

### Requirement: Auto-promote trusted global learnings into static packs
**Reason**: Unreviewed AI output must not become static data.

**Migration**: Replaced by "Learned checklists are proposed for review". The learning cache is unchanged.
