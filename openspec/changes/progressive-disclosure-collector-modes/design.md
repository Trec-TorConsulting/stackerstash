# Design

## Context

`User` currently stores `display_name` and `onboarding_dismissed_at`, while `Workspace` stores `default_currency`, `auto_sort_enabled`, `collection_completeness_report_enabled`, and `buyback_spreads`. Subscription entitlements (`dealer_suite`) are computed from `PlanTier.DEALER_PRO` and govern commercial Buy Desk/POS/CRM endpoints, not collector UI disclosure.

## Goals / Non-Goals

**Goals:**
- Serve beginners, advanced collectors, and dealers from the exact same underlying indexed item schema and local static corpus.
- Persist `experience_mode` per user so preferences follow the user across vaults and Web/iOS/Android devices.
- Keep mode switching instantaneous (optimistic local update + PATCH sync) and completely non-destructive.

**Non-Goals:**
- Changing billing entitlements for Dealer Pro Buy Desk, POS, or Customer CRM.
- Returning stripped/mutated DB records or deleting item data when a user switches from `DEALER` to `BEGINNER`.

## Decisions

### 1. User-Level Field (`User.experience_mode`)
- Add `experience_mode` (`CharField(12)`, choices: `BEGINNER`, `ADVANCED`, `DEALER`, default `BEGINNER`, `db_index=True`) on `User`.
- Expose on `GET /api/v1/accounts/me`, `PATCH /api/v1/accounts/me`, and auth login/session bootstrap payload so Web and Mobile know the mode immediately on load without extra round trips.
- Cache in client state/local storage (non-sensitive UI pref) with optimistic toggle in both Settings and the Scan screen header.

### 2. Progressive Disclosure Presentation Matrix
| Surface | `BEGINNER` ("Guided Discovery") | `ADVANCED` ("Attribution") | `DEALER` ("Speed & Attribution") |
|---|---|---|---|
| Metallurgy / Mintage | Plain-English summary badges ("90% Silver — worth at least melt") | Exact alloy, weight ± tolerance, mintage & survival | Compact tabular specs + conditional rarity ratio |
| Transition Years | Prominent scale-prompt card (`3.11g` vs `2.50g`, magnet check) | Compact inline badge + quick selector | Inline badge with instant keyboard/tap variant picker |
| Varieties & Errors | Top-10 PMD false-alarm filter & guided triage CTA | Filtered `FS`/`VAM`/`Overton`/`Sheldon`/`CONECA` pickers | All pickers expanded + batch attribution presets |
| Strike / Surface | Collapsed under "More Details" | Series-filtered chips (`FS`/`FB`/`FBL`/`FH`/`DMPL`/`RD`/`RB`/`BN`) | Inline chips + Details/CAC/Slab generation fast toggles |
| Populated Stored Fields | Still visibly shown if non-empty (read-only badge or summary) | Editable inline | Editable inline with dense grid layout |

### 3. Plain-English Translation Layer
Implement a pure, deterministic helper (`formatBeginnerCallouts`) reading the same static corpus fields (`metal_type`, `purity`, `mintage`, `survival_estimate_ms65`, `is_key_date`, `transition_variant`) so copy stays consistent across Web and Mobile without duplicating numismatic facts.

## Risks / Trade-offs

- **Confusion between `DEALER` UX mode and `DEALER_PRO` plan:** Mitigate with clear copy: `"Dealer View (Layout Preference)"` vs. `"Dealer / Shop Pro (Buy Desk, POS & CRM Plan)"`.
- **Hiding previously entered advanced fields in Beginner Mode:** Mitigate with the rule that non-empty saved fields (e.g., an existing `vam_number` or `strike_designation`) remain displayed in a clean summary even in `BEGINNER` mode.
