# Tasks

## 1. Checklist, samples, and feedback API

- [x] 1.1 Add `onboarding_dismissed_at`, `pending_checkout_tier`, `CollectionItem.is_sample`, and `ProductFeedback`, plus sample insert/delete and `POST /api/v1/feedback`. Verify API tests for dismiss persistence, 409 on a non-empty vault, sample deletion leaving a real item, and feedback storage without echoing secrets.

## 2. Presets

- [x] 2.1 Add Maple, 10 oz silver bar, `$10` face `US_90_CIRC` (7.15 ozt), 1/10 oz Gold Eagle, and 1 Goldback (`0.001` ozt, `.9999`) to `ITEM_PRESETS`. Verify the presets API test returns those keys and the Goldback weight.

## 3. Dashboard, palette, and checkout

- [x] 3.1 Show the checklist and sample action on `DashboardPage.tsx`, and add the command palette to `Layout.tsx` using sidebar visibility rules and the item search API. Verify a frontend test for dismiss, sample confirm, and `Ctrl+K` navigation to `/scan`.
- [x] 3.2 After a verified email, start monthly Checkout from `pending_checkout_tier` or `?plan=`, and do not call Checkout while unverified or after HTTP 409. Verify the auth and billing UI tests for those three branches.

## 4. Theme

- [x] 4.1 Add the pre-paint theme script, Light/Dark/System setting, and semantic color tokens, then apply them to marketing, auth, the app shell, dashboard, vault, scan, item detail, and settings. Extract a section from `ScanAddPage.tsx`, `ItemDetailPage.tsx`, or `CollectionPage.tsx` only when that file is being recolored, without changing its save or filter behavior. Verify the theme unit test for `system`/`dark`/`light` and run the existing scan, collection, and item-detail tests.

## 5. What's new and help

- [x] 5.1 Add `whatsNew.ts` and the once-per-version dialog, and update the help article that covers presets and the first-run checklist. Verify a frontend test that the dialog shows once per version key and stays dismissed after reload.

## 6. Browser pass for this change

- [x] 6.1 With the web app running, walk register-with-plan (stop before a real Stripe charge if keys are absent and confirm the request shape), empty dashboard checklist, sample insert and delete, command palette, and light and dark theme on dashboard and vault. Verify those flows work on a desktop viewport and a narrow mobile viewport, and fix any break before marking this done.
