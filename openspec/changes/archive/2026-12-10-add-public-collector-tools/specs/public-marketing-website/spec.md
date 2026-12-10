# Spec Delta

## ADDED Requirements

### Requirement: Confirmed newsletter signup
The marketing newsletter control SHALL be a form, not a `mailto:` link. A new address SHALL stay pending until its confirmation link is opened, and the API SHALL not reveal whether the address already exists. Unsubscribe SHALL work without an account. With Resend unset, the form SHALL say signup is unavailable.

#### Scenario: New address stays pending until confirm
- **WHEN** a visitor submits a new email and has not opened the confirmation link
- **THEN** the address is stored as pending and is not counted as subscribed

#### Scenario: Confirmation completes the subscription
- **WHEN** the visitor opens a valid confirmation link
- **THEN** the address is marked subscribed and a repeat visit says it is already confirmed

#### Scenario: Marketing page does not use mailto
- **WHEN** a visitor views the newsletter control on `/`
- **THEN** the control is a form and its action is not `mailto:`

### Requirement: Capability showcase uses product screenshots
Each interactive capability showcase tab on the marketing site SHALL include at least one screenshot of the real product with alt text. Screenshots SHALL come from a demo workspace and SHALL NOT show a personal collection, an API key, a card number, or an internal hostname.

#### Scenario: Visitor opens a showcase tab
- **WHEN** a visitor selects a capability tab on `/` or `/features`
- **THEN** the panel shows a product screenshot with alt text in addition to the workflow copy
