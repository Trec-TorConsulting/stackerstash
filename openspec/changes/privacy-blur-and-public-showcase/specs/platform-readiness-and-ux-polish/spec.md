# Spec Delta

## ADDED Requirements

### Requirement: One-tap Coin-Show Privacy Blur mode
The frontend SHALL provide a one-tap Privacy Blur toggle in the persistent app header that masks total portfolio value, cost basis, unrealized/realized P&L, and container `location_notes` across Dashboard, Collection, Containers, and Item Detail while keeping item specs and cert lookups usable.

#### Scenario: Enabling Privacy Blur at a coin show
- **WHEN** a user clicks the Privacy Blur toggle in the header
- **THEN** all aggregate dollar balances, purchase prices, P&L figures, and container location notes immediately mask to `••••••` / `Hidden` and persist across route navigation until toggled off
