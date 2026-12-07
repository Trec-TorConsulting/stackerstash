# Design

## Context

See proposal.md for why the display name must be singular. The PWA wordmark, web manifest, and marketing pages already say `Stacker Stash`. The native Welcome Back badge, Expo `name`, generated iOS `CFBundleDisplayName`, Android `app_name`, and a few document titles still said `Stackers Stash`.

`mobile/ios` and `mobile/android` are generated and gitignored. `app.json` `name` is the source for the next prebuild. The checked-out native projects also need their display strings updated so the next local build matches.

## Goals / Non-Goals

**Goals:**

- One user-visible product name across PWA, iOS, and Android.
- Leave install identity and stored credentials working.

**Non-Goals:**

- Renaming `stackerstash.com`, bundle ids, storage keys, the URL scheme, or the Xcode target `StackersStash`.
- Rewriting archived OpenSpec history.
- Changing copy that refers to precious-metals collectors rather than the product.

## Decisions

1. **Change display strings only.** Home-screen labels come from Expo `name`, iOS `CFBundleDisplayName`, and Android `app_name`. The Xcode product/target stays `StackersStash` because Pods and the workspace path are wired to it.
2. **Update the local generated projects in place** for `CFBundleDisplayName`, permission strings, and `app_name`, and set `app.json` so a later prebuild does not restore the plural name.
3. **Keep OpenSpec context aligned** by setting the project app name in `openspec/config.yaml` to `Stacker Stash` so later changes do not reintroduce the plural.

## Risks / Trade-offs

- [A clean prebuild could recreate native projects from `app.json`] → `app.json` display name and permission strings are updated, so regeneration keeps `Stacker Stash`.
- [Existing home-screen installs keep the old label until the next native build] → JS login copy updates on reload; the icon label updates on the next iOS/Android build.
- [Archived proposals still say `Stackers Stash`] → Those records stay historical. Live specs and docs use the singular name.

## Migration Plan

1. Ship the string updates in the web and mobile JS bundles.
2. Rebuild iOS and Android so the home-screen name and permission dialogs pick up `app.json` and the generated plist/strings.
3. No data migration. Rollback is reverting the display strings; identifiers do not change.
