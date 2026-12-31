# Proposal: Vault-Based Album Suggestions

## Why

Users with a growing vault (for example, several Morgan Dollars or Lincoln Cents) don't always realize which official Registry & Album templates match items they already own, or how close they are to completing a set. Suggesting matching templates directly from their current vault with a one-click "Start Album" action makes it effortless to spin up a set, auto-match owned items, and immediately see what is missing.

## What Changes

- **Backend Suggestions Endpoint**: Add `GET /api/v1/registry/templates/suggestions` to scan the workspace's active vault items against unstarted official `RegistryTemplate`s using `slot_matches`, returning ranked template suggestions with `matched_count`, `slot_count`, `completion_pct`, and `sample_titles`.
- **Web Albums & Registry UI**: Display a "Suggested for Your Vault" section on `AlbumsPage` with match counts and one-click **Start Album** (`auto_match: true`).
- **Mobile Albums & Registry UI**: Display "Suggested from Your Vault" cards in `CreateAlbumForm` (`parityScreens.tsx`) with one-tap creation and auto-matching.

## Capabilities

### Added Capabilities
- `registry-albums-and-wantlists`: Suggest official registry templates based on active items already in the user's vault and allow one-click album creation with auto-matching.

## Impact

- `backend/apps/registry/engine.py`
- `backend/apps/registry/api.py`
- `frontend/src/lib/api.ts`
- `frontend/src/pages/AlbumsPage.tsx`
- `mobile/src/services/parityApi.ts`
- `mobile/src/screens/more/parityScreens.tsx`
