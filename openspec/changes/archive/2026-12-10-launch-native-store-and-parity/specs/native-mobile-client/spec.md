# Spec Delta

## ADDED Requirements

### Requirement: Native More screens are real workflows
Date-titled list screens SHALL NOT satisfy the More tab. Albums, Want List, Alerts, and Verification SHALL use fields the user enters. The other More hubs SHALL open a detail view and SHALL keep the existing tier and viewer gates.

#### Scenario: New album uses the name the user typed
- **WHEN** an editor creates an album named `Morgan Dollars`
- **THEN** the album is stored with that name and the app opens it

#### Scenario: Alert rule is an explicit threshold
- **WHEN** an editor creates a silver spot rule below `30` USD
- **THEN** the rule is stored with that metal, operator, and threshold, and the screen can pause it

#### Scenario: Viewer cannot create from a More screen
- **WHEN** a `VIEWER` opens Albums or Alerts
- **THEN** create and delete actions are unavailable

### Requirement: EAS build profiles
The mobile project SHALL include `eas.json` with `development`, `preview`, and `production` build profiles for iOS and Android. The production profile SHALL not fall back to the debug keystore. `mobile/README.md` SHALL document `eas build` and `eas submit` for both stores and SHALL state that store listing text and screenshots are submitted by an operator with the Apple and Google accounts. This repository SHALL NOT contain store passwords or API keys.

#### Scenario: Production profile is present and documented
- **WHEN** a developer opens `mobile/eas.json` and `mobile/README.md`
- **THEN** the three profiles exist and the README shows the build and submit commands without embedding secrets

### Requirement: Universal links open the native app
The site SHALL serve public Apple and Android app-link files for invite and item URLs on `stackerstash.com`, generated from build configuration. An installed app SHALL open invite acceptance from `https://stackerstash.com/invite/{token}`. Unset team id or certificate fingerprint SHALL NOT publish a guessed value.

#### Scenario: Installed app opens an invite link
- **WHEN** a device with the production app opens `https://stackerstash.com/invite/{token}`
- **THEN** the app navigates to invite acceptance for that token

#### Scenario: Well-known files are public
- **WHEN** a client requests `/.well-known/apple-app-site-association` without a session
- **THEN** the server returns the association file with a JSON content type
