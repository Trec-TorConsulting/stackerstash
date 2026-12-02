# Change: Harden Infrastructure, Kubernetes, Nginx, CI/CD, and Object Storage

## Why

Audit Pod 10 (`pod10_devops_deploy_docs_tests.md`) uncovered 3 Critical and 9 High infrastructure, CI/CD, Kubernetes security, and deployment-readiness gaps:

1. **Zero CI/CD Pipelines & Supply-Chain Controls (`P10-OPS-01`):** `.github/workflows/` does not exist; builds and Helm deploys run manually from developer laptops (`README.md:109-124`) overwriting mutable `:0.1.0` tags with zero SBOMs, image vulnerability scanning, or Cosign signatures. `scripts/security_and_coverage.sh` omits `mobile/`, runs `manage.py check --deploy` without `--fail-level WARNING`, and uses a weak `git grep` secret regex.
2. **Insecure Kubernetes Workloads & Drift (`P10-SEC-03`, `P10-SEC-04`, `P10-OPS-02`, `P10-OPS-04`):** `deploy/chart/templates/*` defines zero `securityContext` settings (`frontend/Dockerfile` runs Nginx as `root`), zero `NetworkPolicy` manifests, no `PodDisruptionBudget` or `HPA`, concurrent `initContainers: migrate` races, `RollingUpdate` double-fire on Celery Beat, `512Mi` OOMKill limits for 4 OpenCV/ONNX Gunicorn workers, hardcoded `changeme` `DATABASE_URL` overriding `envFrom` Secret, and `DisallowedHost` probe crash-loops.
3. **Broken `docker-compose.yml` & Unhardened Nginx (`P10-OPS-03`, `P10-OPS-07`, `P10-TST-03`):** `docker-compose.yml` omits the `stackerstash-backend` network alias required by `frontend/nginx.conf:20`, ignores `.env`, hardcodes `DJANGO_DEBUG=true`, drops `--timeout 120`, and lacks migration gating. `frontend/nginx-security-headers.conf` omits `Strict-Transport-Security`, COOP, and CORP, while `nginx.conf` omits `X-Real-IP`/`X-Forwarded-For`/`Host` on `/super-admin/`, `/static/`, and `/media/`.
4. **Blocking `/media` Serving & PVC Risk (`P10-OPS-05`):** `backend/config/urls.py:38` serves `/media` synchronously through `django.views.static.serve` over a 20Gi Longhorn PVC lacking `helm.sh/resource-policy: keep`, starving Gunicorn workers and risking irreversible photo loss.

## What Changes

- Add `.github/workflows/ci.yml` and `.github/workflows/release.yml` with `gitleaks`, Python/Frontend/Mobile test & audit gates, `manage.py check --deploy --fail-level WARNING`, `hadolint`, `helm lint`/`trivy config`, immutable `sha-<git_sha>` + SemVer multi-arch builds, Trivy image scanning, CycloneDX SBOMs, and Cosign signing.
- Harden `frontend/Dockerfile` (`nginxinc/nginx-unprivileged:1.27-alpine` on port `8080`) and `backend/Dockerfile` with non-root users and pinned `@sha256:` base image digests.
- Harden `deploy/chart/` with Pod Security `restricted` `securityContext`, `automountServiceAccountToken: false`, default-deny `NetworkPolicy`, `PodDisruptionBudget`, `HPA`, `Recreate` strategy on Beat, Helm `pre-upgrade,pre-install` migration `Job`, probes on all 4 workloads with explicit `Host` headers, `1Gi`–`2Gi` memory limits, Secret-only DB/Redis TLS URLs, `www.stackerstash.com` TLS/redirect, and `/super-admin` Gateway access restriction.
- Add HSTS, COOP, CORP, and tightened CSP to `frontend/nginx-security-headers.conf` and fix proxy header forwarding in `frontend/nginx.conf`.
- Fix `docker-compose.yml` network alias, `env_file`, `service_completed_successfully` migration service, `backend` healthcheck, `--timeout 120`, `127.0.0.1` bindings, and Redis auth.
- Add S3/Cloudflare R2 `django-storages[s3]` support for `/media` (with `X-Accel-Redirect` + `helm.sh/resource-policy: keep` for self-hosted PVC deployments).

## Impact

- **Affected Specs:** `k3s-deployment` (MODIFIED), `seo-social-and-edge-delivery` (MODIFIED), `ci-cd-and-object-storage` (NEW)
- **Affected Code:** `.github/workflows/`, `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, `frontend/nginx-security-headers.conf`, `docker-compose.yml`, `deploy/chart/`, `backend/config/{settings.py,urls.py,health.py}`, `scripts/security_and_coverage.sh`, `.env.example`, `.gitignore`
