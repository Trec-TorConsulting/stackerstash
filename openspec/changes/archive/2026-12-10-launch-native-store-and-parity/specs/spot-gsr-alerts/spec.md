# Spec Delta

## ADDED Requirements

### Requirement: Native push delivery
The system SHALL register an Expo push token for a signed-in device that grants permission and SHALL deliver spot, GSR, portfolio, and want-list alerts to that user's enabled devices in addition to email and web push. Logout and account deletion SHALL remove the token. A denied permission SHALL leave email and web push working.

#### Scenario: Enabled device receives a spot alert
- **WHEN** a spot rule fires for a user who has an enabled native push token
- **THEN** the system submits a push for that token and still applies the rule cooldown

#### Scenario: Logout drops the device token
- **WHEN** the user signs out on that device
- **THEN** the stored push token for that device is deleted and later alerts are not sent to it

#### Scenario: Denied permission does not remove email
- **WHEN** the user denies the OS notification prompt
- **THEN** native push stays off and email delivery for the rule is unchanged
