# Spec Delta

## MODIFIED Requirements

### Requirement: Advanced and Dealer Mode speed and attribution UX
In `ADVANCED` and `DEALER` modes, Web PWA and Native Mobile SHALL expose inline searchable `FS`/`VAM`/`Overton`/`Sheldon`/`CONECA` pickers filtered dynamically by `static_ref_key`, series-validated strike/color designation chips, and, when a sourced estimate exists, conditional-rarity indicators comparing `survival_estimate_ms65` against original `mintage`.

#### Scenario: Dealer opens a 1921-D Morgan Dollar
- **WHEN** a user in `DEALER` mode opens a `1921-D Morgan Dollar`
- **THEN** the UI exposes searchable `VAM` attribution pickers filtered to `1921-D Morgan Dollar`, eligible `DMPL`/`PL` chips, and, when a sourced estimate exists, survival-vs-mintage conditional-rarity metrics inline
