# Spec Delta

## ADDED Requirements

### Requirement: Native download CTAs use store listings
The marketing native-apps section SHALL use configured App Store and Play Store URLs as the primary actions when those URLs are set. An empty URL SHALL send that platform to the web app or `/docs`, not the GitHub source tree. A source link MAY stay in the footer.

#### Scenario: Store URLs are the download buttons
- **WHEN** App Store and Play Store URLs are configured and a visitor views the native apps section
- **THEN** the iOS and Android actions open those store URLs

#### Scenario: Missing store URL does not point at the source tree
- **WHEN** the Play Store URL is empty
- **THEN** the Android primary action does not use the GitHub mobile tree URL
