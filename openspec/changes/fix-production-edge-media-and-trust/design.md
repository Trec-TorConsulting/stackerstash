# Design

## Context

See proposal.md. HTML security headers live in `frontend/nginx-security-headers.conf` and are included on document locations, not on `/api/`. Django's API middleware already sends `microphone=()`. `serve_media` in `backend/config/urls.py` can redirect to S3, emit `X-Accel-Redirect`, or call `django.views.static.serve`. `frontend/nginx.conf` has no internal media location. The live Helm release is the HomeLab chart (`~/Projects/Personal/HomeLab-Redo/stackerstash`, whose `README.md` recipe now uses a bumped `$TAG` pinned in `values.yaml` and Helm 4 `--rollback-on-failure`); `deploy/chart/` is the sketch CI lints. `GOOGLE_PLAY_PACKAGE_NAME` defaults to `com.stackerstash.app` while `mobile/app.json` uses `com.stackerstash.mobile`. The privacy table in `frontend/src/data/marketingCatalog.ts` already lists OpenAI and Anthropic as optional BYOK subprocessors, but still lists `"HomeLab K3s"` and generic `"Transactional email provider"`.

## Goals / Non-Goals

**Goals:**

- Unblock same-origin microphone on documents.
- Stop production Gunicorn from streaming media bytes.
- Make the k3s spec and README agree that the HomeLab chart is live, `deploy/chart/` is a linted sketch, and production images are pinned in `values.yaml` with a bumped release tag (`$TAG`, `sha-<git_sha>`, or `@sha256:` digest) rather than a reused floating tag.
- Align the Play package default with the app id.
- Name the processors the product already uses without dropping OpenAI or Anthropic BYOK rows.

**Non-Goals:**

- Editing the HomeLab chart in the other repository. This change updates the contract and runbook so the operator configures that chart cleanly.
- Provisioning a new R2 bucket. The cluster secret already has the storage env vars or the operator sets them.
- Platform Gemini copy (`add-managed-vision-allowance`).

## Decisions

1. **Document policy and API policy stay separate.** Add `microphone=(self)` only in the nginx snippet used by HTML. Do not change the API middleware string. `camera=(self)` is already required for guided capture on the document.
2. **Media image origins are substituted at container start.** `frontend/docker-entrypoint.sh` (new) runs `envsubst` on the CSP line for `MEDIA_IMG_ORIGINS`. Empty means `img-src 'self' data: blob:` only. The backend setting of the same name is documentation; nginx is what the browser enforces.
3. **Production default path is object storage.** `USE_X_ACCEL_REDIRECT` stays false in the cluster. Compose may set it when both services mount `./backend/media`. The internal location is `internal;` and aliases that mount. Split pods without the mount must not enable the flag; a Django check when `DEBUG` is false fails startup if X-Accel is on and `MEDIA_STORAGE_BACKEND` is not local-with-shared-mount (`MEDIA_ACCEL_VOLUME=true`). That flag is the explicit operator acknowledgement.
4. **K3S release tags.** Keep the `README.md` `$TAG` + `values.yaml` bump + Helm 4 `--rollback-on-failure` workflow landed in PR #149, and update `openspec/specs/k3s-deployment/spec.md` so it no longer contradicts `README.md` by claiming `deploy/chart/` is authoritative. Accept bumped SemVer `$TAG` values pinned in `values.yaml`, `sha-<git_sha>` tags, or `@sha256:` digests; disallow rolling on an unbumped/floating tag.
5. **Subprocessor copy.** Hosting row: "Stacker Stash production infrastructure (United States)". Email row: Resend. Add Cloudflare Web Analytics (optional, the beacon). Add Sentry (optional). Object storage row: "S3-compatible object storage (Cloudflare R2 or equivalent)" marked optional because self-host can stay on disk. Preserve the existing Stripe, Google Gemini, OpenAI, Anthropic (Claude), OpenRouter / Groq, and Market APIs rows. Remove the HomeLab name.

## Risks / Trade-offs

- [CSP `img-src` missing the bucket breaks every photo] → Roll `MEDIA_IMG_ORIGINS` in the same deploy as `MEDIA_STORAGE_BACKEND=s3`. A frontend test renders the expected CSP fixture from the template.
- [Startup check blocks a cluster that still uses local media] → The check fails only when `DEBUG=false` and media would be served via `django.views.static.serve` (local without `MEDIA_ACCEL_VOLUME=true`, or X-Accel without `MEDIA_ACCEL_VOLUME=true`). Local dev (`DEBUG=true`) stays exempt.
- [Acoustic ping still needs a user gesture and a real mic] → The policy change only removes the browser block. The lab code is unchanged.

## Migration Plan

Set the bucket env vars, deploy frontend and backend together, then confirm a signed image loads. Rollback is the previous pinned `$TAG` in `values.yaml` (or Helm 4 `--rollback-on-failure`). Do not roll the startup check forward while leaving production on local Gunicorn media streaming.

## Open Questions

None. The bucket vendor stays whatever the existing endpoint URL is.
