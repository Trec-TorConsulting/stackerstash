# Spec Delta

## ADDED Requirements

### Requirement: Tabbed settings navigation and all-vaults overview dashboard
The system SHALL organize workspace configuration, user profile details, BYOK API credentials, and billing management into distinct tabbed views (**Profile & Account**, **Vaults & Sharing**, **API Keys**, and **Billing & Subscriptions**), and SHALL provide an All-Vaults dashboard summarizing item counts, total market valuation, melt value, and active role across all owned and shared vaults.

#### Scenario: User navigates between settings tabs
- **WHEN** a user opens Settings and clicks the "Profile & Account" or "Vaults & Sharing" tab
- **THEN** the system switches the active view smoothly without scrolling through unneeded BYOK credentials or billing panels

#### Scenario: User views All-Vaults dashboard
- **WHEN** a user navigates to the Vaults tab or accesses the All-Vaults view
- **THEN** the system displays a comparative card for each available vault showing vault name, default currency, item count, total market value, melt value, and role badge (Owner, Editor, Viewer), with a one-click button to make it the active vault
