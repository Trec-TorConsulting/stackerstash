## ADDED Requirements

### Requirement: Suggest official album templates from current vault inventory
The system SHALL evaluate active items in the user's workspace against official `RegistryTemplate`s not yet started by that workspace and expose `GET /api/v1/registry/templates/suggestions` returning ranked suggestions with `template_id`, `slug`, `name`, `category`, `subcategory`, `matched_count`, `slot_count`, and `completion_pct`. Both Web (`AlbumsPage`) and Mobile (`AlbumsScreen`) SHALL display these suggestions with a one-click action to create the album with `auto_match: true` so matched items are slotted immediately and missing slots are visible.

#### Scenario: User with Morgan Dollars receives a Morgan Dollars album suggestion
- **WHEN** a workspace owns multiple active Morgan Dollars and does not yet have a Morgan Dollars album
- **THEN** `GET /api/v1/registry/templates/suggestions` returns the Morgan Dollars template with `matched_count > 0` and Web/Mobile display a one-click button to start and auto-match that album

#### Scenario: Already-started templates are excluded from suggestions
- **WHEN** a workspace already has an album created from a `RegistryTemplate`
- **THEN** that template is omitted from `GET /api/v1/registry/templates/suggestions`
