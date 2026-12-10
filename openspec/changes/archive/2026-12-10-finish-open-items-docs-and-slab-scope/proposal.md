## Why

Three follow-ups from the previous release work were left open:

- **Single-sided Slab uploads wait silently.** The identify gate (`canIdentifyFiles`) requires both sides for `SLAB`, added on purpose in commit `45bdce2`. The Skip Back banner and its spec cover only Coins and Paper Notes, so a single Slab photo has no prompt and no escape hatch; the user only sees the Identify button stay usable with no explanation.
- **The user-documentation spec says 18 BYOK providers.** The enum has 20 members, and `README.md` and `docs/USER_GUIDE.md` already document all 20.
- **The public subprocessor list omits the AI providers that process user data.** OpenAI and Anthropic are optional BYOK providers that receive item photos when a vault owner configures a key, but they are not listed.

The README deploy example also needed fixing: it used `0.1.0` tags that the chart does not use, and its Helm flags included the deprecated `--atomic` flag.

## What Changes

- Add `SLAB` to the Web upload Skip Back gate (banner, Identify gate, and Save gate) so Coins, Slabs, and Paper Notes behave the same way. Update the missing-sides copy to match.
- Narrow nothing else: the identify hold for Slabs is unchanged, and it is now paired with the Skip Back prompt.
- Add OpenAI and Anthropic (Claude) rows to `SUBPROCESSORS` in `frontend/src/data/marketingCatalog.ts`.
- Rewrite the README "Deploy to K3S" section to use a `$TAG` variable, require bumping the `image:` tags in HomeLab `values.yaml` before `helm upgrade`, and use `--rollback-on-failure` instead of `--atomic`.
- Correct the BYOK provider count in the user-documentation requirement from 18 to 20.

## Out of Scope

- Removing the `HomeLab` subprocessor row or adding Resend, Cloudflare, Sentry, and object storage rows. Those belong to `fix-production-edge-media-and-trust`, which owns that copy.
- Switching image tags to `sha-<git_sha>` or digests. `fix-production-edge-media-and-trust` proposes that scheme; this change keeps the semver tags the chart pins today.
