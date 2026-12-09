# Spec Delta

## MODIFIED Requirements

### Requirement: Comprehensive User Guide and Migration How-Tos
The customer-facing how-tos SHALL be the help center at `https://stackerstash.com/docs`. The repository SHALL keep `docs/USER_GUIDE.md` as the developer copy of vault creation, Live Spot pricing, Vision AI scanning, CSV migration from CoinSnap/Numista/PCGS/NGC, container organization, BYOK settings, and Django Admin setup. The top of that file SHALL point readers who want the customer guide to `https://stackerstash.com/docs`.

#### Scenario: User looks up CoinSnap migration steps
- **WHEN** a developer opens `docs/USER_GUIDE.md`
- **THEN** they find step-by-step instructions for exporting a CSV from CoinSnap, Numista, PCGS/NGC, or spreadsheets and importing it via the Stacker Stash Migration Wizard

#### Scenario: Customer is sent to the website guide
- **WHEN** a reader opens `docs/USER_GUIDE.md`
- **THEN** the top of the file links to `https://stackerstash.com/docs` as the customer help center
