## ADDED Requirements

### Requirement: Accurate Stackers Stash documentation across README, USER_GUIDE, and mobile README
The system SHALL synchronize `README.md`, `docs/USER_GUIDE.md`, and `mobile/README.md` with `/super-admin/` vs `/admin`, valid TOC anchors, `https://stackerstash.com` mobile API URL, Trading Cards, Goldbacks, Local-First OCR, all 18 BYOK providers, Billing/Shared Vaults, and unified `Stackers Stash` branding.

#### Scenario: Documentation matches live routes, features, and links
- **WHEN** a user or operator follows `README.md`, `docs/USER_GUIDE.md`, or `mobile/README.md`
- **THEN** Django Admin links point to `/super-admin/`, Global Admin links point to `/admin`, TOC anchor #6 resolves, mobile API URL points to `https://stackerstash.com`, and all 18 BYOK providers and card/Goldback/mobile features are documented
