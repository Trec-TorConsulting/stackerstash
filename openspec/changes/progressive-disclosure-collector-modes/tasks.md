# Tasks

## 1. Backend Preference Persistence

- [x] 1.1 Add indexed `experience_mode` (`BEGINNER` | `ADVANCED` | `DEALER`, default `BEGINNER`) to `User` in `backend/apps/accounts/models.py` with migration.
- [x] 1.2 Expose and validate `experience_mode` on `GET/PATCH /api/v1/accounts/me` and auth/session bootstrap responses without coupling it to `PlanTier.DEALER_PRO`.

## 2. Shared Copy & Plain-English Callout Rules

- [x] 2.1 Implement deterministic plain-English beginner callout generator (metallurgy, mintage/key-date, transition scale prompts, Top-10 PMD false-alarm checklist) matching backend corpus facts.

## 3. Web PWA (`frontend/`)

- [x] 3.1 Wire `experience_mode` into auth/user context, `SettingsPage.tsx`, onboarding selector, and a quick-switcher in header and `ScanAddPage.tsx`.
- [x] 3.2 Apply progressive disclosure rendering to `ScanDetailsForm.tsx`, `ItemDetailPage.tsx`, and `NumismaticSpecsCard.tsx` (ensuring non-empty saved fields always remain visible).

## 4. Native Mobile (`mobile/`)

- [x] 4.1 Wire `experience_mode` into auth context, `SettingsScreen.tsx`, and scan header quick-switcher.
- [x] 4.2 Apply progressive disclosure rendering to `ScanReviewScreen.tsx`, `ItemDetailScreen.tsx`, and `ItemFormModal.tsx`.

## 5. Verification

- [x] 5.1 Add backend tests verifying default `BEGINNER`, PATCH validation, bootstrap sync, and decoupling from `DEALER_PRO` entitlements.
- [x] 5.2 Add frontend Vitest and mobile Jest tests confirming mode switching preserves stored fields and renders Beginner callouts vs. Advanced/Dealer pickers.
