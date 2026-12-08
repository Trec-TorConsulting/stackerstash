# Spec Delta

## ADDED Requirements

### Requirement: Appraisal merges local static reference specs before guessing
The system SHALL include a confident local static reference match (and local paper/serial analyzers when applicable) as an explicit specification source during appraisal merge, applying it to empty non-USER fields before or alongside external catalog providers, and before AI inferred specs fill remaining gaps.

#### Scenario: Static mintage preferred over AI guess when both available
- **WHEN** appraisal has a static match mintage and an AI `inferred_specs.mintage` for an empty item field
- **THEN** the item stores the static mintage with static provenance rather than the AI value

#### Scenario: AI still fills gaps static data lacks
- **WHEN** static match lacks designer but AI inferred specs include designer and the field is empty
- **THEN** designer is stored with AI provenance after static merge leaves it empty

### Requirement: Appraisal records key-date and collectibility-aligned facts when known
The system SHALL persist key-date status from local reference onto the item when matched (dedicated field or equivalent attribute) during appraisal/hydration, and SHALL NOT rely solely on AI `collectibility_tier` as the only stored key-date signal when the corpus provides an explicit flag.

#### Scenario: Key-date flag stored from corpus during appraisal
- **WHEN** appraisal matches a corpus row with `is_key_date=true` and the item lacks key-date metadata
- **THEN** the item stores key-date true for client display after appraisal
