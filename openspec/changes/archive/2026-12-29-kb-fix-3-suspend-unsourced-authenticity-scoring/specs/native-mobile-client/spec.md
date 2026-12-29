# Spec Delta

## ADDED Requirements

### Requirement: Gated live acoustic capture on iOS
The iOS client SHALL offer live acoustic capture only for items with a measured acoustic profile, SHALL submit readings for server scoring, and SHALL fail gracefully when capture is unavailable or permission is denied.

#### Scenario: No profile
- **WHEN** an iPhone user opens the Verification Lab for an item without a measured profile
- **THEN** live capture is not offered

#### Scenario: Capture unavailable
- **WHEN** a measured profile exists but microphone access is denied
- **THEN** a non-blocking message appears and manual checks remain usable

## REMOVED Requirements

### Requirement: Live Acoustic Coin Ping Verification via AVAudioEngine and vDSP
**Reason**: Verdicts depended on unsourced profiles.

**Migration**: Replaced by "Gated live acoustic capture on iOS".
