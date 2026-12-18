# Spec Delta: Physical Authenticity Verification

## ADDED Requirements

### Requirement: Expanded acoustic ping and high-risk counterfeit diagnostic registry
The system SHALL expand `PING_FREQUENCIES_HZ` and `HIGH_RISK_COUNTERFEITS` in `authentication.py` to cover major 1 oz and fractional bullion coins (Gold Buffalo, Silver/Gold Britannia, Silver Libertad, Philharmonic, fractional Gold Eagles) and high-risk numismatic targets (Trade Dollars, Pre-1933 Gold, 1914-D/1922-Plain/1955-DDO cents, 1932-D/S quarters).

#### Scenario: Acoustic ping lookup for Gold Buffalo or Silver Britannia
- **WHEN** the verification service or UI queries `PING_FREQUENCIES_HZ` for a 1 oz American Gold Buffalo or 1 oz Silver Britannia
- **THEN** it returns the fundamental and harmonic frequencies (Hz), diameter, and tolerance percentage

#### Scenario: Counterfeit alert for Trade Dollar or Pre-1933 Gold
- **WHEN** an item matches a high-risk counterfeit target such as an 1877-CC Trade Dollar or Pre-1933 $2.50/$5/$20 Gold Eagle
- **THEN** the system surfaces the target's `risk_level`, `common_fakes`, and weight/diameter/die `diagnostics`
