# Spec Delta

## ADDED Requirements

### Requirement: Docs link on the public site
The public header, the mobile navigation drawer, and the site footer SHALL include a Docs link to `/docs` alongside the existing marketing links.

#### Scenario: Desktop visitor opens Docs from the header
- **WHEN** a visitor activates Docs in the public header
- **THEN** the site navigates to `/docs`

#### Scenario: Mobile visitor opens Docs from the drawer
- **WHEN** a visitor on a mobile viewport opens the menu and activates Docs
- **THEN** the site navigates to `/docs` and the drawer can still be closed with the button or Escape
