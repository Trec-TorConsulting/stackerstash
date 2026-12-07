# Spec Delta

## ADDED Requirements

### Requirement: Singular Stacker Stash display name on native clients
The iOS and Android clients SHALL present the product name as singular `Stacker Stash` on the signed-out login badge, registration title, home-screen label, camera and photo permission prompts, and collaborator invite share text. Technical identifiers SHALL remain unchanged.

#### Scenario: Welcome Back login shows the singular name
- **WHEN** a signed-out user opens the native sign-in screen
- **THEN** the badge reads `STACKER STASH` above the Welcome Back heading

#### Scenario: Home screen and permission prompts use the singular name
- **WHEN** the app is installed on iOS or Android and the system asks for camera or photo access
- **THEN** the home-screen label and the permission copy say `Stacker Stash`

#### Scenario: Invite share text uses the singular name
- **WHEN** an owner shares a vault invite from the native client
- **THEN** the share title and message name `Stacker Stash` and do not say `Stackers Stash`

#### Scenario: Bundle identity stays stable
- **WHEN** the display name is corrected
- **THEN** the bundle id, URL scheme, and existing Xcode target name are not renamed
