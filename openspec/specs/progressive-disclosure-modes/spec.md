# progressive-disclosure-modes Specification

## Purpose
Provides user-selectable `BEGINNER` ("Guided Discovery"), `ADVANCED`, and `DEALER` ("Speed & Attribution") progressive-disclosure modes across Web PWA and Native Mobile backed by the exact same static corpus and indexed item schema.

## Requirements

### Requirement: Beginner Mode guided discovery UX
In `BEGINNER` mode, Web PWA and Native Mobile SHALL translate raw metallurgy, mintage, and transition-year facts into plain-English callouts (e.g., `"90% Silver — worth at least melt value"`), surface prominent scale/magnet prompt cards for transitional years (`1982` cent, `1943` cent, `1942–1945` war nickel, `1965–1970` 40% Kennedy, `1979-P` SBA), and offer a Top-10 PMD false-alarm checklist before saving potential error coins.

#### Scenario: Beginner scans a 1982 Lincoln Cent
- **WHEN** a user in `BEGINNER` mode scans or selects a `1982 Lincoln Cent`
- **THEN** the UI displays a prominent plain-English prompt card instructing them to weigh the coin (`3.11 g = Copper`, `2.50 g = Zinc`) and compare Large vs. Small Date

#### Scenario: Beginner views potential error coin
- **WHEN** a user in `BEGINNER` mode sees a doubling or edge anomaly prompt
- **THEN** the UI surfaces the Top-10 PMD false-alarm checklist (machine doubling, dryer coins, vise jobs, plating blisters) before encouraging error attribution

### Requirement: Advanced and Dealer Mode speed and attribution UX
In `ADVANCED` and `DEALER` modes, Web PWA and Native Mobile SHALL expose inline searchable `FS`/`VAM`/`Overton`/`Sheldon`/`CONECA` pickers filtered dynamically by `static_ref_key`, series-validated strike/color designation chips, and, when a sourced estimate exists, conditional-rarity indicators comparing `survival_estimate_ms65` against original `mintage`.

#### Scenario: Dealer opens a 1921-D Morgan Dollar
- **WHEN** a user in `DEALER` mode opens a `1921-D Morgan Dollar`
- **THEN** the UI exposes searchable `VAM` attribution pickers filtered to `1921-D Morgan Dollar`, eligible `DMPL`/`PL` chips, and, when a sourced estimate exists, survival-vs-mintage conditional-rarity metrics inline

### Requirement: Mode switching is non-destructive and decoupled from billing
Switching between `BEGINNER`, `ADVANCED`, and `DEALER` modes SHALL be available on all subscription tiers without altering `PlanTier.DEALER_PRO` commercial entitlements, and SHALL never delete, clear, or mutate any stored field on a `CollectionItem`.

#### Scenario: Free-tier user switches to Dealer View safely
- **WHEN** a `FREE`-tier user switches `experience_mode` from `DEALER` to `BEGINNER` and back to `DEALER`
- **THEN** the preference persists across devices, all previously saved `vam_number`/`strike_designation` fields remain intact in both the database and visible summary, and Buy Desk/POS/CRM remain gated to `DEALER_PRO`
