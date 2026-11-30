## ADDED Requirements

### Requirement: Complete Web/PWA Feature Parity on Native Mobile
The native iOS and Android mobile clients SHALL provide complete functional parity with the Web/PWA platform, including CSV collection import, multi-vault administration, collaborator role management, advanced multi-facet search/filtering, and user settings/BYOK keys.

#### Scenario: User imports collection CSV on mobile
- **WHEN** a user accesses the Import screen on the mobile app and selects a CSV file (e.g. CoinSnap export) via the system document picker
- **THEN** the mobile app parses headers, previews mapped columns, validates rows, and uploads items to the active vault with progress feedback

#### Scenario: User manages multiple vaults and collaborators on mobile
- **WHEN** a user opens the Vault management tab in the mobile client
- **THEN** the user can create new vaults, switch active vaults, invite collaborators via email, and assign roles (Owner, Admin, Member, Viewer)

#### Scenario: User applies advanced faceted filters on mobile
- **WHEN** a user opens the filter modal on the mobile collection list
- **THEN** the user can filter simultaneously by category, metal type, grading service, grade range, year range, containers, tags, and value range

#### Scenario: User configures custom AI API keys (BYOK) on mobile
- **WHEN** a user opens Settings in the mobile app and enters custom API keys (OpenAI, Anthropic, Gemini)
- **THEN** the mobile app securely persists the keys to the user's workspace credentials on the backend
