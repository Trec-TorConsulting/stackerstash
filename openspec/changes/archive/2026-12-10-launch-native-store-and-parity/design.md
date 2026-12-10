# Design

## Context

See proposal.md. Native More screens in `mobile/src/screens/more/parityScreens.tsx` all render `ParityListScreen`, and several create rows with an ISO date title. Account deletion and Restore Purchases already exist on `SettingsScreen`. Alerts already deliver email and web push. There is no `eas.json` and no `/.well-known` app-link files. Marketing native CTAs point at the GitHub tree.

## Goals / Non-Goals

**Goals:**

- Give the More tab real create and detail flows against the existing APIs.
- Register Expo push tokens and fan out alert notifications.
- Add EAS profiles and public app-link files generated from env.
- Point marketing CTAs at stores when URLs exist.

**Non-Goals:**

- Submitting the binary to App Store or Play from this repo.
- Rebuilding Stripe Checkout inside the app. Native purchases stay on the existing IAP path.
- Replacing the camera or the vault list.

## Decisions

1. **One screen file per former parity export.** Albums, Want List, and Alerts get forms that post the same fields the web app posts. The other hubs get a list plus a detail route that renders the row's real fields and the web-equivalent actions already supported by `parityApi` or the domain API. Where the mobile API client lacks a detail call, add it next to the existing list method. Do not invent a second backend.
2. **Push through Expo.** `expo-notifications` gets the token. `DevicePushToken` stores user, token, platform, and `enabled`. The alert dispatcher calls `exponent-server-sdk` (Python) when a rule fires. Logout and account deletion delete the user's tokens for that device or all devices. Want-list match notifications use the same sender from the existing want-list task.
3. **App links are templates.** `frontend/public/.well-known/*.template.json` is substituted at container start from `APPLE_TEAM_ID` and `ANDROID_CERT_SHA256`. If either is empty, that file is not served (404) rather than published with a fake id. Local tests render the template with fixture values.
4. **EAS profiles do not contain secrets.** `development` is a dev client, `preview` is internal distribution, `production` is store. README lists `eas build --profile production` and `eas submit` and says credentials live in EAS.
5. **Store URLs are empty constants.** `APP_STORE_URL` and `PLAY_STORE_URL` in `marketingCatalog.ts`. Empty primary CTA goes to `/` web signup or `/docs`, not `GITHUB_MOBILE_URL`. Footer may keep the source link.

## Risks / Trade-offs

- [Parity screens regress RBAC] → Each new screen test includes a viewer who does not see create, matching the existing mobile RBAC tests.
- [Expo push quota and token rot] → Delete tokens Expo reports as `DeviceNotRegistered`.
- [Associated-domain file wrong until env is set] → 404 is preferable to a file Apple rejects and caches. The README lists the two env vars next to the other production secrets.

## Migration Plan

New token table. Old list screens are replaced in the navigator in the same release as the new screens so there is no duplicate route. Rollback restores `parityScreens.tsx`. Push stays quiet until a device registers.

## Open Questions

None. Store submission itself stays an operator follow-up in the README, not a guessed checklist item with a fake listing URL.
