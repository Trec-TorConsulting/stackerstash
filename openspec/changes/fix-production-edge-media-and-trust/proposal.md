# Proposal

## Why

Several public-launch edges are wrong in production even though nearby specs already describe the intended system. Verification Lab microphone capture is blocked by `Permissions-Policy`, signed media can still be streamed by Gunicorn, the Kubernetes spec still contradicts itself about `deploy/chart/` vs. the live HomeLab chart, the Android package id does not match the app, and the public privacy table still says the host is a homelab.

## What Changes

- Allow same-origin microphone on HTML documents so Verification Lab acoustic ping works in production (`microphone=(self)`). API responses stay `microphone=()`.
- Production media MUST leave the Gunicorn worker. `MEDIA_STORAGE_BACKEND=s3` redirects to a private S3-compatible or Cloudflare R2 object. `USE_X_ACCEL_REDIRECT` is valid only when the nginx process and the media files share a volume and nginx has an internal `/_internal_media/` location. Split pods without that volume use object storage, not `django.views.static.serve`.
- When images redirect off-origin, `img-src` includes the configured media origin. Same-origin `/media/` remains the URL the app requests.
- Resolve the k3s spec conflict: the live chart is `~/Projects/Personal/HomeLab-Redo/stackerstash`, `deploy/chart/` stays a linted sketch, and production rolls use a bumped release tag pinned in `values.yaml` (e.g., SemVer `$TAG`, `sha-<git_sha>`, or `@sha256:` digest) with Helm 4 `--rollback-on-failure` rather than reusing a floating tag.
- Default `GOOGLE_PLAY_PACKAGE_NAME` to `com.stackerstash.mobile`, matching `mobile/app.json` and `APPLE_BUNDLE_ID`.
- Rewrite the public subprocessor table so it does not say "HomeLab K3s". Name Resend, Cloudflare Web Analytics, optional Sentry, Stripe, and S3-compatible object storage while preserving the existing BYOK rows (Gemini, OpenAI, Anthropic, OpenRouter/Groq, and Market APIs).

Assumptions: object storage vendor is whatever `AWS_S3_ENDPOINT_URL` points at (R2-compatible). This change does not pick a new host. Platform Gemini for managed scans is disclosed by `add-managed-vision-allowance`, not here.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `seo-social-and-edge-delivery`: Microphone permission and media image origins on the edge.
- `k3s-deployment`: Authoritative chart, pinned bumped release image reference, and off-worker media.
- `ci-cd-and-object-storage`: X-Accel only with a shared media volume; otherwise object storage.
- `tiered-access-and-billing`: Google Play package id matches the Android application id.
- `public-marketing-website`: Public subprocessor names match the processors the product actually uses.
- `physical-authenticity-verification`: Acoustic ping is allowed by the production document policy.

## Impact

- `frontend/nginx.conf`, `frontend/nginx-security-headers.conf`, `backend/config/urls.py`, `backend/config/settings.py`.
- `frontend/src/data/marketingCatalog.ts` and the privacy page tests.
- `docs/OPERATIONS_RUNBOOK.md` media path (and keeping `README.md`'s `$TAG` + `values.yaml` bump + `--rollback-on-failure` K3S recipe aligned with `k3s-deployment`). No edit to the HomeLab chart from this repo; the spec tells operators what that chart must reference.
- `mobile/app.json` package id stays `com.stackerstash.mobile`.
