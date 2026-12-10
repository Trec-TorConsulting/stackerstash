## 1. Slab Skip Back in the Web Upload Flow

- [x] 1.1 Add `SLAB` to `needsFrontBack` and the missing-sides copy in `frontend/src/pages/ScanAddPage.tsx`; verify the "prompts for a Back photo on Slab uploads and Skip Back unlocks Identify and Save" test in `frontend/src/__tests__/intake.test.tsx` passes.

## 2. Subprocessor List

- [x] 2.1 Add OpenAI and Anthropic rows to `SUBPROCESSORS` in `frontend/src/data/marketingCatalog.ts`; verify the privacy test in `frontend/src/__tests__/marketingSeo.test.tsx` finds both names.

## 3. Deploy Documentation

- [x] 3.1 Rewrite the README "Deploy to K3S" section to use `$TAG`, require the `values.yaml` tag bump before `helm upgrade`, and use `--rollback-on-failure`; verify `README.md` no longer contains `0.1.0` or an `--atomic` command.

## 4. Spec Correction

- [x] 4.1 MODIFIED "Skip Back option for single-sided photo upload intake" to cover Coins, Slabs, and Paper Notes, with the other-categories scenario updated; verify the synced main spec matches the delta.
- [x] 4.2 MODIFIED "Accurate Stacker Stash documentation across README, USER_GUIDE, and mobile README" to say all 20 BYOK providers; verify the enum has 20 members in `backend/apps/accounts/models.py`.

## 5. Gates and Archive

- [x] 5.1 Run `npm run test:coverage` in `frontend/` and confirm it exits 0 with the 100% gate, and `npm run build` passes.
- [x] 5.2 Run `openspec validate finish-open-items-docs-and-slab-scope` and `openspec validate --specs`.
- [x] 5.3 Archive as `2026-12-10-finish-open-items-docs-and-slab-scope` and verify the main specs contain the corrected text.
