# corpus-grounded-identification Specification

## Purpose

Limits AI in identification to observing the item and choosing among corpus candidates, and measures where the corpus falls short.

## Requirements

### Requirement: AI returns observations
Identification requests to AI SHALL ask for what is visible: category, inscribed text, date, mint mark, denomination, design features, stamped weight and purity, holder and label text, and visible condition. They SHALL NOT ask for catalog facts that are not visible.

#### Scenario: Coin photo
- **WHEN** a coin photo is sent to AI
- **THEN** the response schema has fields for visible features and none for mintage, diameter or composition

#### Scenario: Stamped bar
- **WHEN** a bar shows `10 oz .999`
- **THEN** the stamped weight and purity are returned as observations

### Requirement: Candidate retrieval
The system SHALL retrieve a bounded, ranked list of corpus candidates from observed text, date, denomination, issuer, category and visual similarity, tolerating OCR errors and alternative names.

#### Scenario: Noisy OCR
- **WHEN** OCR text has a misspelled legend and a valid year
- **THEN** the intended type appears in the candidate list

#### Scenario: Conflicting year
- **WHEN** a candidate type was not issued in the observed year
- **THEN** it is excluded or ranked below consistent candidates

#### Scenario: Bounded
- **WHEN** retrieval runs
- **THEN** no more than the configured number of candidates is returned within the time budget

### Requirement: AI chooses among candidates
When candidates exist, AI SHALL be given their identifiers and distinguishing visible features and SHALL return one identifier, a shortlist, or none. Identifiers outside the list SHALL be rejected.

#### Scenario: Selection
- **WHEN** AI selects a listed candidate consistent with its observations
- **THEN** that candidate becomes the identification

#### Scenario: Invented identifier
- **WHEN** AI returns an identifier that was not offered
- **THEN** the selection is discarded

#### Scenario: Contradiction
- **WHEN** the selected candidate conflicts with an observed date
- **THEN** the result is not accepted automatically

### Requirement: Two-step resolution when retrieval is empty
If local evidence yields no candidates, the system SHALL retrieve again using the AI observations and resolve deterministically when exactly one candidate fits.

#### Scenario: Resolved after observation
- **WHEN** OCR found nothing and AI observations fit one issue
- **THEN** that issue is used without a second AI call

### Requirement: Catalog facts come from data
For a resolved issue, catalog facts SHALL be filled from the corpus and then from authoritative catalog providers. For any item, AI output SHALL NOT supply mintage, composition, dimensions, designer or catalog numbers, except values legibly printed on the item or its label.

#### Scenario: Known issue
- **WHEN** an issue with mintage is resolved
- **THEN** the mintage comes from the corpus

#### Scenario: Printed number
- **WHEN** a slab label shows a catalog number
- **THEN** that number is kept as an observation

#### Scenario: Gap in a known issue
- **WHEN** the resolved issue has no designer
- **THEN** designer stays empty

### Requirement: Uncovered items are identified honestly
When no candidate fits, the system SHALL return an identification built from observations, mark it as not in the catalog, and keep user editing available.

#### Scenario: Unknown medal
- **WHEN** no candidate fits a medal
- **THEN** the candidate carries the observed text and a not-in-catalog marker, with catalog facts empty

### Requirement: Users can pick another candidate
When several candidates remain plausible, scan review on web and mobile SHALL let the user choose one, and the chosen candidate's facts SHALL be applied.

#### Scenario: User choice
- **WHEN** a user picks the second candidate
- **THEN** the form shows that candidate's facts

### Requirement: Prompts carry no embedded catalog
Static prompt text SHALL NOT contain catalog tables such as weights, mintages, privy lists or specification lists. Such facts SHALL reach AI only as retrieved candidate context.

#### Scenario: Prompt audit
- **WHEN** static prompts are checked in CI
- **THEN** no catalog tables are found

### Requirement: Fallback telemetry
Each identification and appraisal SHALL record the resolving stage, escalation reasons, category, resolved or best candidate type, and missing catalog fields. Records used for aggregate reporting SHALL exclude images, user identifiers, serial numbers and certification numbers.

#### Scenario: Escalated scan
- **WHEN** a scan escalates because the mint mark was unreadable
- **THEN** the event records that reason and the stage that resolved it

#### Scenario: Missing fact
- **WHEN** a resolved issue lacks a catalog field
- **THEN** the event records the issue and field

### Requirement: Ranked coverage backlog
Operators SHALL be able to view fallback events aggregated by reason, category, type and missing field over a date range, ordered by frequency.

#### Scenario: Weekly review
- **WHEN** an operator opens the report for the last seven days
- **THEN** the most frequent gaps appear first with counts

### Requirement: Measured rollout
The grounded pipeline SHALL be evaluated against a labeled image set before replacing the current pipeline, and SHALL be switchable by configuration.

#### Scenario: Evaluation
- **WHEN** the evaluation runs
- **THEN** it reports identification accuracy and AI call rate for both pipelines
