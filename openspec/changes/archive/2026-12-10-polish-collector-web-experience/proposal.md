# Proposal

## Why

The signed-in product can do dealer, tax, and verification work, and a new collector still lands on an empty dashboard with a long sidebar. Pricing sends people to Settings to pay. The UI is dark-only. Quick-add presets exist in the API and are easy to miss. There is no jump bar, no sample collection, no in-app feedback, and no changelog.

## What Changes

- First-run checklist on the dashboard: add an item, import a CSV, and optionally add a vision key. Dismiss persists on the user.
- Empty vaults can insert a labeled sample set (`is_sample=true`) and delete that set in one action. Non-empty vaults do not get samples mixed in.
- Command palette (`Cmd/Ctrl+K`) jumps to destinations the user can open and searches item titles in the active vault.
- A pricing CTA that arrives as `/register?plan=<paid tier>` starts Stripe Checkout after the email is verified, instead of only telling the user to open Settings.
- Light, dark, and system theme. Default is system. Both themes meet the existing contrast bar.
- Surface one-tap presets on Scan / Add and the empty vault, and add the missing stacker presets: 1 oz Maple, 10 oz silver bar, $10 face 90% silver, 1/10 oz Gold Eagle, and 1 Goldback.
- In-app feedback (signed-in note stored for the operator) and a What's New dialog once per shipped version.
- Theme work may extract sections out of `ScanAddPage.tsx`, `ItemDetailPage.tsx`, and `CollectionPage.tsx`. Behavior of those flows stays the same except for the features listed above.

Assumptions: sample rows are synthetic and obviously named. Feedback is stored in Postgres and emailed to support only when Resend is configured. What's New is a static list in the frontend, not a CMS.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `platform-readiness-and-ux-polish`: Onboarding, samples, command palette, theme, presets, feedback, and changelog.
- `tiered-access-and-billing`: Selected paid plan continues into Stripe Checkout after email verification.

## Impact

- Dashboard, auth, layout, scan/add, collection, settings, and a new feedback endpoint under the accounts API.
- `backend/apps/catalog/presets.py` and preset tests.
- Help articles that mention theme, presets, and the first-run checklist.
- No change to native navigation in this change.
