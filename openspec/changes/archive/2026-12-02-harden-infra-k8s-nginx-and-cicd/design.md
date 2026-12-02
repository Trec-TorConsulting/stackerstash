# Design: Harden Infrastructure, Kubernetes, Nginx, CI/CD, and Object Storage

## Context

Audit Pod 10 (`pod10_devops_deploy_docs_tests.md`) showed that while local test discipline is strong, the delivery, container, Kubernetes, Nginx, Compose, and media-storage layers have critical production-readiness and security gaps.

## Key Architectural Decisions

### 1. GitHub Actions CI/CD & Supply-Chain Hardening
- **PR Gate (`.github/workflows/ci.yml`):**
  - Secret scan: `gitleaks detect --redact --verbose`.
  - Backend: Ruff, Bandit, `pip-audit` against locked `uv.lock`, `manage.py check --deploy --fail-level WARNING`, and `pytest` against PostgreSQL 16 + Redis 7 service containers with branch coverage enabled.
  - Frontend: `npm audit --audit-level=moderate`, ESLint, `tsc --noEmit`, Vitest, and SSR prerender build.
  - Mobile: `npm audit --audit-level=moderate`, `tsc --noEmit`, and Jest.
  - Containers & IaC: `hadolint` on `backend/Dockerfile` and `frontend/Dockerfile`, `helm lint deploy/chart`, and `trivy config deploy/chart`.
- **Release Pipeline (`.github/workflows/release.yml`):** Multi-arch `docker buildx` tagged with `sha-<git_sha>` and SemVer, `trivy image` gate, `syft` CycloneDX SBOM generation, and `cosign` keyless/KMS signing.
- **Local Script Alignment:** Update `scripts/security_and_coverage.sh` to mirror `--fail-level WARNING`, `mobile/` checks, and `helm lint`.

### 2. Non-Root Containers & Pinned Base Digests
- **`frontend/Dockerfile`:** Switch from `nginx:1.27-alpine` (UID 0, port 80) to `nginxinc/nginx-unprivileged:1.27-alpine@sha256:...` listening on port `8080`.
- **`backend/Dockerfile`:** Pin Python base image by `@sha256:` digest and run Gunicorn/Celery as an explicit non-root user (`appuser`).

### 3. Kubernetes Pod Security, Resilience & Secret Hygiene
- **Pod Security (`restricted`):** Set `automountServiceAccountToken: false`, pod-level `runAsNonRoot: true` + `seccompProfile: RuntimeDefault`, and container-level `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem: true`, `capabilities: { drop: ["ALL"] }` with bounded `emptyDir` mounts (`/tmp`, `/var/cache/nginx`, `/var/run`).
- **Probes & Migrations:** Add `Host: stackerstash.com` to backend `/healthz` and `/readyz` probes, add probes to `frontend`, `worker`, and `beat`, move migrations to a Helm `pre-upgrade,pre-install` `Job` hook, and set `strategy.type: Recreate` on `beat-deployment.yaml`.
- **Availability & Limits:** Raise `backend`/`worker` memory limits to `1Gi`–`2Gi` with Gunicorn `--max-requests 500 --max-requests-jitter 50`, add `PodDisruptionBudget` (`minAvailable: 1`), `HorizontalPodAutoscaler`, and `topologySpreadConstraints`, and add default-deny ingress/egress `NetworkPolicy` manifests.
- **Secrets & Ingress:** Remove `DATABASE_URL`/`REDIS_URL` from `values.yaml` and Pod `env:` overrides, require `sslmode=require` and `rediss://`, add `www.stackerstash.com` to `Certificate`/`HTTPRoute`, add HTTP->HTTPS and `www`->apex 301 routes, restrict `/super-admin` via Gateway/Zero-Trust policy, and sanitize `/readyz` errors when `DEBUG=False`.

### 4. Nginx Security Headers & `docker-compose.yml` Fixes
- Add `Strict-Transport-Security: max-age=31536000; includeSubDomains`, `Cross-Origin-Opener-Policy: same-origin`, and `Cross-Origin-Resource-Policy: same-origin` to `frontend/nginx-security-headers.conf`, and forward `Host`, `X-Real-IP`, `X-Forwarded-For`, and `X-Forwarded-Proto` on all proxy blocks in `frontend/nginx.conf`.
- In `docker-compose.yml`, add `networks: default: aliases: ["stackerstash-backend"]` to `backend`, wire `env_file: [.env]`, add a one-shot `migrate` service, add a `/readyz` healthcheck on `backend`, restore `--timeout 120`, bind dev ports to `127.0.0.1`, enable Redis password auth, and mount a persistent volume for `beat`.

### 5. S3/R2 Object Storage & `X-Accel-Redirect` Media Delivery
- Integrate `django-storages[s3]` (Cloudflare R2 / AWS S3 private bucket) behind `MEDIA_STORAGE_BACKEND=s3`, returning short-lived presigned URLs after HMAC validation in `serve_media`, while using Nginx `X-Accel-Redirect` + `"helm.sh/resource-policy": "keep"` on `pvc.yaml` for self-hosted PVC deployments.
