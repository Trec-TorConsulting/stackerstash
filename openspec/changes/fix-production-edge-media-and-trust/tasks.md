# Tasks

## 1. Document microphone and media image policy

- [ ] 1.1 Set HTML `Permissions-Policy` to `camera=(self), microphone=(self), geolocation=()` in `frontend/nginx-security-headers.conf`, and substitute `MEDIA_IMG_ORIGINS` into document `img-src` from a frontend entrypoint. Leave the Django API policy at `camera=(), microphone=(), geolocation=()`. Verify a test or fixture that the HTML snippet contains `microphone=(self)` and the API middleware string does not, and that an empty `MEDIA_IMG_ORIGINS` keeps `img-src 'self' data: blob:`.

## 2. Off-worker media

- [ ] 2.1 Add the internal `/_internal_media/` location and the compose shared mount path in `frontend/nginx.conf` and `docker-compose.yml`. Verify `nginx -t` against the config (or the repo's existing nginx render check) shows `internal` on that location.
- [ ] 2.2 Fail Django startup when `DEBUG` is false and media would still be streamed by `django.views.static.serve` (local backend without `MEDIA_ACCEL_VOLUME=true`, or X-Accel without that flag). Verify `backend/tests/test_config.py` covers the failing and the allowed S3 and shared-volume cases.

## 3. Package id and public processor names

- [ ] 3.1 Default `GOOGLE_PLAY_PACKAGE_NAME` to `com.stackerstash.mobile` and reject IAP payloads whose package or bundle does not match. Verify the billing test for a mismatched Android package and the unset-default test.
- [ ] 3.2 Replace the HomeLab subprocessor row and name Resend, Cloudflare Web Analytics, optional Sentry, and optional S3-compatible storage in `frontend/src/data/marketingCatalog.ts`, while preserving existing Stripe, Gemini, OpenAI, Anthropic (Claude), OpenRouter/Groq, and Market APIs rows. Verify `marketingSeo.test.tsx` no longer finds `HomeLab` and still asserts `Resend`, `OpenAI`, and `Anthropic`.

## 4. Deploy contract docs

- [ ] 4.1 Update `docs/OPERATIONS_RUNBOOK.md` with the S3 versus shared-volume media choice and verify `README.md` keeps the `$TAG` + `HomeLab-Redo/stackerstash/values.yaml` bump + Helm 4 `--rollback-on-failure` recipe (never `helm upgrade` `deploy/chart/`).

## 5. Verification Lab regression

- [ ] 5.1 Add a frontend test that the Listen control is still rendered and that a `NotAllowedError` shows the error toast without saving a passing log. Verify `npx vitest run` for the verification lab test file passes.
