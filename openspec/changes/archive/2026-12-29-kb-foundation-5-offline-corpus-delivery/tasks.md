# Tasks

## 1. Contract and server

- [x] 1.1 Add the chunk contract and CI check, fix both cascades to read real chunks, and verify tests against built fixtures.
- [x] 1.2 Generate and publish deltas in the release job and verify an applied delta equals the full build.
- [x] 1.3 Enforce the core size budget and generalize the pack manifest, and verify CI and API tests.

## 2. Mobile

- [x] 2.1 Add `expo-sqlite` storage and verified atomic sync and verify tests for partial and corrupt downloads.
- [x] 2.2 Start sync at launch and foreground and verify with an integration test and an airplane-mode device check.

## 3. Web

- [x] 3.1 Add atomic switching and delta verification to `offlineReferenceCascade.ts` and verify with tests.

## 4. Interface

- [x] 4.1 Add pack management and sync status to both settings screens, document them in `docs/USER_GUIDE.md`, and verify with component and browser tests.
