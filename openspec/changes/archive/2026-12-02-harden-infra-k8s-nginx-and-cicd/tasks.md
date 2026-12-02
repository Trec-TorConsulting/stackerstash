# Tasks: Harden Infrastructure, Kubernetes, Nginx, CI/CD, and Object Storage

## 1. CI/CD Pipelines & Assurance Scripts
- [x] 1.1 Create `.github/workflows/ci.yml` running `gitleaks`, backend (Ruff, Bandit, `pip-audit`, `manage.py check --deploy --fail-level WARNING`, Postgres+Redis pytest), frontend (`npm audit`, ESLint, `tsc`, Vitest, SSR build), mobile (`npm audit`, `tsc`, Jest), `hadolint`, `helm lint`, and `trivy config`.
- [x] 1.2 Create `.github/workflows/release.yml` building immutable `sha-<git_sha>` + SemVer multi-arch images, scanning with Trivy, generating CycloneDX SBOMs, and signing with Cosign.
- [x] 1.3 Update `scripts/security_and_coverage.sh`, root `.gitignore`, and `.env.example` to include `--fail-level WARNING`, mobile checks, missing secret/dump/keystore patterns, and all 14+ runtime/security env vars.

## 2. Dockerfiles, Nginx & Docker Compose
- [x] 2.1 Pin `@sha256:` base digests in `backend/Dockerfile` and `frontend/Dockerfile`, and switch `frontend/Dockerfile` to `nginxinc/nginx-unprivileged:1.27-alpine` on port `8080` as non-root.
- [x] 2.2 Add `Strict-Transport-Security`, `Cross-Origin-Opener-Policy`, and `Cross-Origin-Resource-Policy` to `frontend/nginx-security-headers.conf`, and forward `Host`, `X-Real-IP`, `X-Forwarded-For`, and `X-Forwarded-Proto` across all proxy blocks in `frontend/nginx.conf`.
- [x] 2.3 Fix `docker-compose.yml` (`stackerstash-backend` network alias, `env_file: [.env]`, one-shot `migrate` service, `backend` healthcheck, `--timeout 120`, `127.0.0.1` port bindings, Redis auth, and Beat persistent volume).

## 3. Kubernetes Helm Chart Hardening (`deploy/chart/`)
- [x] 3.1 Add Pod Security `restricted` `securityContext` (`runAsNonRoot`, `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem`, `drop: ["ALL"]`, `seccompProfile: RuntimeDefault`), `automountServiceAccountToken: false`, and `emptyDir` mounts to all 4 Deployments.
- [x] 3.2 Add default-deny ingress/egress `NetworkPolicy`, `PodDisruptionBudget`, `HorizontalPodAutoscaler`, `topologySpreadConstraints`, `Recreate` strategy on `beat-deployment.yaml`, and a Helm `pre-upgrade,pre-install` migration `Job` hook.
- [x] 3.3 Remove plaintext `DATABASE_URL`/`REDIS_URL` from `values.yaml` and `env:` overrides, add `Host` headers to backend probes, add probes to `frontend`/`worker`/`beat`, right-size memory (`1Gi`–`2Gi`), add `imagePullSecrets`, and annotate `pvc.yaml` with `helm.sh/resource-policy: keep`.
- [x] 3.4 Update `certificate.yaml` and `httproute.yaml` for `www.stackerstash.com` canonical 301 + HTTP->HTTPS redirects, restrict `/super-admin` access, remove `/healthz`/`/readyz` from public `HTTPRoute`, and sanitize `/readyz` errors in `backend/config/health.py` when `DEBUG=False`.

## 4. S3/R2 Object Storage & Verification
- [x] 4.1 Integrate `django-storages[s3]` in `backend/config/settings.py` and `backend/config/urls.py` for private S3/Cloudflare R2 media storage with `X-Accel-Redirect` fallback for self-hosted PVCs.
- [x] 4.2 Update `frontend/src/__tests__/marketingSeo.test.tsx` and `frontend/src/test-setup.ts` to validate HSTS/COOP/CORP/CSP headers, Nginx proxy headers, and isolated `localStorage`/`sessionStorage` mocks, and verify `helm lint` + `docker compose config`.
