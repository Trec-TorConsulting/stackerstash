# Spec Delta

## ADDED Requirements

### Requirement: Indexed grading, strike, color, Details, CAC, and slab-generation columns
`CollectionItem` SHALL store `numeric_grade`, `photograde_user_grade`, `strike_designation`, `color_designation`, `is_details_grade`, `details_reason`, `surface_problems`, `cac_sticker`, `eye_appeal_tier`, and `slab_generation` with composite `(workspace, <field>)` B-tree indexes covering those fields plus `grade` and `estimated_grade`.

#### Scenario: Vault sorts numerically by grade instead of alphabetically
- **WHEN** a user requests `GET /api/v1/catalog/items?sort=-numeric_grade` on a vault containing `G-4`, `VF-20`, `AU-58`, `MS-63`, and `MS-65`
- **THEN** items return in exact Sheldon order: `MS-65`, `MS-63`, `AU-58`, `VF-20`, `G-4`

#### Scenario: Vault filters by strike designation or problem coin flag
- **WHEN** a user requests `GET /api/v1/catalog/items?strike_designation=FBL` or `is_details_grade=true` or `cac_sticker=GREEN`
- **THEN** `list_items` executes indexed SQL filters scoped to the workspace and returns matching items only
