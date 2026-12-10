# Spec Delta

## MODIFIED Requirements

### Requirement: Automatic grade estimation for raw gradeable items
The system SHALL estimate a condition grade (`estimated_grade`, `estimated_grade_range`, and `estimated_grade_rationale`) using Sheldon (1–70) for coins, PMG (1–70) for paper currency, or the TCG/Sports 1–10 scale (with centering, corners, edges, and surface sub-notes plus raw condition tier `NM`/`LP`/`MP`/`HP`/`DMG`) for trading cards whenever an item has `grading_service == "NONE"` and is a gradeable category (`COIN`, `PAPER`, `FLIPPER`, `ROUND`, `CARD`). A certified slab grade, a `USER`-locked estimated grade, or a stored observation for the current exact photo bytes SHALL satisfy this requirement without a new provider call.

#### Scenario: Appraising a raw coin with obverse and reverse photos
- **WHEN** an appraisal runs for an ungraded coin (`grading_service == "NONE"`) with uploaded photos and no stored grade for those exact photo bytes
- **THEN** the AI appraisal inspects wear, luster, strike, and contact marks to populate `estimated_grade` (e.g., `AU55`), `estimated_grade_range` (e.g., `AU50–AU58`), and `estimated_grade_rationale`

#### Scenario: Appraising a raw trading or Pokémon card with front and back photos
- **WHEN** an appraisal runs for an ungraded `CARD` item (`grading_service == "NONE"`) with uploaded photos and no stored grade for those exact photo bytes
- **THEN** the AI appraisal evaluates centering, corners, edges, and surface (holo scratches/whitening) to populate `estimated_grade` on the 1–10 scale (e.g., `PSA 8 Est.` or `8`), `estimated_grade_range` (e.g., `7–8.5`), `raw_condition`, and `estimated_grade_rationale`

#### Scenario: Preserving certified slab grades
- **WHEN** an appraisal runs for an item that already has a third-party slab (`grading_service != "NONE"` and `grade` is set)
- **THEN** the system does not overwrite the certified `grade` and skips raw grade estimation

#### Scenario: Preserving user-entered estimated grade
- **WHEN** a user has manually entered an `estimated_grade` and locked it via `specs_provenance`
- **THEN** the system preserves the user's `estimated_grade` while still surfacing any AI range/rationale in the appraisal history

#### Scenario: Stored photo observation is not re-inspected
- **WHEN** an appraisal runs for a raw coin whose current photo bytes already have a stored grade, range, and rationale
- **THEN** the system keeps that observation and does not send those photos to the AI provider for grading
