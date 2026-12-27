# Spec Delta

## ADDED Requirements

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
