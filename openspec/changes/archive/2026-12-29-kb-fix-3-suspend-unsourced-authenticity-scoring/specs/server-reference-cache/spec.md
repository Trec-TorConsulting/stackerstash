# Spec Delta

## MODIFIED Requirements

### Requirement: Physical authentication, acoustic ping, and counterfeit alerts
The system SHALL store physical authentication reference metrics—including coin acoustic ping frequencies (Hz) only where a measured profile exists, magnetic response, Sigma electrical conductivity (% IACS / MS/m), mint security features, and high-risk counterfeit alert flags.

#### Scenario: Display authentication metrics for a bullion or classic coin
- **WHEN** a collector views or queries a cataloged coin or bar (such as a 2024 American Silver Eagle, Canadian Silver Maple Leaf, or Morgan Dollar)
- **THEN** the system exposes magnetic/conductivity properties, and mint anti-counterfeit features (such as Type 2 missing-reed notch or RCM Bullion DNA)

#### Scenario: Trigger high-risk counterfeit checklist warning
- **WHEN** an item matches a cataloged high-counterfeit-risk issue (such as 1909-S VDB cent, 1893-S Morgan Dollar, or 1 oz PAMP Fortuna in assay)
- **THEN** the system flags `is_high_counterfeit_risk=true` and surfaces authentication checkpoints without requiring an external API call
