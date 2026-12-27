# raw-item-grade-estimation Specification

## Purpose
Estimates Sheldon or PMG numerical grades, grade ranges, surface/wear rationales, and third-party grading ROI for raw, ungraded, and unslabbed items during appraisal.

## Requirements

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

### Requirement: Third-party grading ROI assessment
The system SHALL compute and expose `grading_upside_usd` (estimated net value change after typical slabbing fees—using numismatic fees for coins/notes and PSA/BGS/CGC fees for trading cards) and a clear recommendation on whether professional grading is financially worthwhile.

#### Scenario: High-value raw key-date coin
- **WHEN** a raw coin's estimated graded value exceeds its raw value by more than typical grading/shipping costs
- **THEN** the UI displays a positive `grading_upside_usd` badge and recommends considering PCGS/NGC/CACG certification

#### Scenario: High-value raw Pokémon or sports card
- **WHEN** a raw `CARD` item's estimated PSA 9/10 value exceeds its raw NM value by more than typical card grading/shipping fees
- **THEN** the UI displays a positive `grading_upside_usd` badge and recommends considering PSA/BGS/CGC certification

#### Scenario: Common bullion or low-value raw coin
- **WHEN** a raw coin or common modern card's value jump from grading is less than typical grading fees
- **THEN** the UI advises keeping the item raw rather than spending fees on certification

### Requirement: Distinct uncertified grade UI presentation
The UI SHALL render an Estimated Grade & Grading ROI card on `ItemDetailPage` for raw gradeable items, clearly labeled as an uncertified AI estimate with one-click manual override.

#### Scenario: Viewing and overriding an estimated grade
- **WHEN** a collector views a raw coin on `ItemDetailPage`
- **THEN** the Estimated Grade card displays the grade badge, range, surface rationale, and an inline edit option to adjust `estimated_grade`

### Requirement: Side-by-side Photograde comparison with high-point wear overlays
The system SHALL let collectors compare their captured obverse and reverse photos side-by-side against grade milestones (`AG-3`, `G-4`, `VG-8`, `F-12`, `VF-20`, `XF-40`, `AU-50`, `MS-63`) using clean-room vector wear-progression plates, ANA-aligned high-point wear checklists, and an optional pluggable CC0/public-domain museum photo slot on both Web PWA and Native Mobile.

#### Scenario: Collector compares raw Morgan Dollar against Photograde milestones
- **WHEN** a user opens Photograde comparison on a raw Morgan Dollar
- **THEN** their obverse/reverse photo displays beside interactive `AG-3` through `MS-63` wear plates highlighting high-point areas (hair over ear, cotton leaves, eagle breast feathers) and selecting a milestone saves `photograde_user_grade` and updates `numeric_grade`

#### Scenario: Pluggable CC0 image slot renders attribution when configured
- **WHEN** a `(series, grade)` entry includes a verified CC0/public-domain museum photo URL and attribution
- **THEN** the comparison slot displays that photo alongside its license/attribution credit; otherwise it falls back cleanly to the bundled vector plate offline

### Requirement: Series-validated strike, color, and multi-problem Details modifiers
The system SHALL expose structured chips for `strike_designation`, `color_designation`, `eye_appeal_tier`, `cac_sticker`, `is_details_grade`, and multi-select `surface_problems` on raw and slabbed items across Web and Mobile, SHALL restrict designations to those valid for the coin series, and SHALL suppress straight-grade MS/PF price-guide premiums whenever `is_details_grade = true` or `surface_problems` is non-empty.

#### Scenario: Invalid designation rejected for series
- **WHEN** a user or API caller attempts to assign `strike_designation = FB` to a `Lincoln Wheat Cent`
- **THEN** the UI hides `FB` and the API returns HTTP 400 naming the eligible series for `FB` (Mercury/Roosevelt Dimes)

#### Scenario: Simultaneous problem flags suppress straight-grade premium
- **WHEN** a user tags a coin with `surface_problems = ["CLEANED", "SCRATCHED"]` and primary `details_reason = CLEANED`
- **THEN** `is_details_grade` is set to `true`, both problems persist on the item, and valuation suppresses straight-grade MS/PF price-guide premiums
