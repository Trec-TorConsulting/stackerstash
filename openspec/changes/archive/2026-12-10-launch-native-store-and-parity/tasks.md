# Tasks

## 1. More workflows

- [x] 1.1 Replace the Albums, Want List, and Alerts parity screens with typed create, detail, and (for alerts) pause/delete flows using the existing APIs. Verify mobile tests that an album named `Morgan Dollars` is sent as that name, a silver-below-30 rule is sent with those fields, and a viewer has no create button.
- [x] 1.2 Add list-plus-detail screens for Deal Finder, Dealer Desk, POS, Tax, Grading, Group Grading, Emergency, Verification, and Syndication, including a weight save on Verification. Verify a mobile test that selecting a row shows its server fields and that a 402 still shows the upgrade alert.

## 2. Native push

- [x] 2.1 Add `DevicePushToken`, Expo token registration, logout and account-deletion cleanup, and fan-out from spot and want-list alert sends via the Expo push API. Verify a backend test that a fired rule submits one push and logout deletes the token, and a mobile test that denying permission does not throw.

## 3. Store project files and app links

- [x] 3.1 Add `mobile/eas.json` with development, preview, and production profiles and document `eas build` and `eas submit` in `mobile/README.md` without secrets. Verify the JSON parses and the README contains those profile names and no password field.
- [x] 3.2 Add well-known templates substituted from `APPLE_TEAM_ID` and `ANDROID_CERT_SHA256`, 404 when unset, and matching associated-domain entries in `mobile/app.json`. Verify a test that fixture env values render both JSON files and empty env does not serve a fake team id.

## 4. Marketing CTAs

- [x] 4.1 Point native-app primary actions at `APP_STORE_URL` and `PLAY_STORE_URL` when set, and at the web app or `/docs` when empty. Verify the marketing test that an empty Play URL does not render `GITHUB_MOBILE_URL` as the Android primary action.

## Workflow follow-up

- Create the Apple and Google listings, fill the two URL constants, and run `eas submit` with the operator's store accounts.
