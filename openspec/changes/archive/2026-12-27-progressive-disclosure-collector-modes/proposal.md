# Proposal

## Why

Stacker Stash serves complete beginners (who need plain-English melt takeaways, scale-check prompts for `1982` cents / `1943` cents / `1942-45` war nickels, and Top-10 false-alarm PMD protection) alongside veteran collectors and dealers (who want instant searchable `FS`/`VAM`/`Overton`/`Sheldon` attribution pickers, series-validated strike-designation chips, conditional-rarity survival ratios, and high-density express workflows). Today, neither backend, Web, nor Mobile has any user-selectable progressive-disclosure experience mode; the only distinction is static accordions and the `PlanTier.DEALER_PRO` billing gate for Buy Desk/POS/CRM.

## What Changes

- **User-scoped `experience_mode` preference (`User`):** Add indexed `experience_mode` (`BEGINNER` | `ADVANCED` | `DEALER`, default `BEGINNER`) on `User`, synced via `GET/PATCH /api/v1/accounts/me` and auth/bootstrap payloads across Web, iOS, and Android, with a one-tap quick-switcher in the app header and scan screen.
- **Strictly decoupled from billing:** Any collector on any subscription tier may choose `BEGINNER`, `ADVANCED`, or `DEALER` UI disclosure mode for free. Commercial tools (Buy Desk, POS, CRM) remain gated by `PlanTier.DEALER_PRO`.
- **Non-destructive UI disclosure:** Switching modes changes presentation density, callouts, and default expanded controls only — it never hides permanently, clears, or deletes any stored indexed field on an item.
- **Beginner Mode ("Guided Discovery"):** Plain-English metallurgy/mintage takeaways (`"90% Silver — worth at least melt value"`, `"Low-mintage key date — verify carefully"`), prominent transition scale-prompt cards (`1982` cent, `1943` cent, `1942-45` war nickel, `1965-70` 40% Kennedy, `1979-P` SBA), and a Top-10 PMD false-alarm checklist before saving.
- **Advanced & Dealer Mode ("Speed & Attribution"):** Inline searchable `FS`/`VAM`/`Overton`/`Sheldon`/`CONECA` pickers filtered by `static_ref_key`, series-validated strike/color designation chips (`FS`, `FB`, `FBL`, `FH`, `DMPL`, `PL`, `RD`/`RB`/`BN`), conditional-rarity survival badges (`survival_estimate_ms65` vs. `mintage`), and dense attribution/verification filter-sort presets.

## Capabilities

### New Capabilities
- `progressive-disclosure-modes`: User-scoped `BEGINNER`, `ADVANCED`, and `DEALER` progressive-disclosure UX modes driven by the same static reference and indexed item schema across Web PWA and Native Mobile.

### Modified Capabilities
- `identity-tenancy`: Add user-level `experience_mode` preference persisted on `User`, exposed in profile/auth endpoints, and decoupled from subscription tier billing entitlements.

## Impact

- **Backend:** `backend/apps/accounts/models.py` + migration (`User.experience_mode`), `backend/apps/accounts/api.py` (`GET/PATCH /api/v1/accounts/me` and auth bootstrap schemas).
- **Web PWA (`frontend/`):** Auth/user context, header & scan quick-switcher, onboarding selector, `ScanDetailsForm.tsx`, `ItemDetailPage.tsx`, `NumismaticSpecsCard.tsx`, `SettingsPage.tsx`.
- **Native Mobile (`mobile/`):** Auth/user context, `SettingsScreen.tsx`, `ScanReviewScreen.tsx`, `ItemDetailScreen.tsx`, `ItemFormModal.tsx`.
