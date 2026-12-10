# Spec Delta

## ADDED Requirements

### Requirement: Production document policy allows the acoustic ping
The Verification Lab Listen action SHALL be able to call `navigator.mediaDevices.getUserMedia({ audio: true })` on the production origin. The frontend document `Permissions-Policy` SHALL include `microphone=(self)`. A failure to obtain the microphone SHALL show the existing error toast and SHALL NOT mark the item physically verified.

#### Scenario: Listen is not blocked by the document policy
- **WHEN** a signed-in user on the production origin taps Listen in Verification Lab and grants the microphone
- **THEN** the page is not rejected by `Permissions-Policy` before the browser permission prompt

#### Scenario: Denied microphone does not verify the item
- **WHEN** the user denies the microphone or the call fails
- **THEN** the UI shows an error and does not write a passing acoustic verification
