# ci-cd-and-object-storage Specification

## Purpose
TBD - created by archiving change harden-infra-k8s-nginx-and-cicd. Update Purpose after archive.

## Requirements

### Requirement: Automated PR quality and security CI pipeline
The system SHALL run `.github/workflows/ci.yml` on every pull request and push to `main`, executing `gitleaks` secret scanning, backend checks (Ruff, Bandit, `pip-audit`, `manage.py check --deploy --fail-level WARNING`, pytest with branch coverage against Postgres and Redis service containers), frontend checks (`npm audit`, ESLint, `tsc --noEmit`, Vitest, SSR build), mobile checks (`npm audit`, `tsc --noEmit`, Jest), Dockerfile lint (`hadolint`), and Helm/IaC scans (`helm lint`, `trivy config`).

#### Scenario: Pull request fails on Django deploy warning or IaC misconfiguration
- **WHEN** a pull request introduces a Django `check --deploy` warning, failing mobile test, or root Kubernetes container
- **THEN** the CI workflow fails and blocks merge to `main`

### Requirement: Immutable multi-arch release, SBOM, and image signing pipeline
The system SHALL run `.github/workflows/release.yml` to build multi-arch (`linux/amd64`, `linux/arm64`) images tagged with immutable `sha-<git_sha>` and SemVer tags, scan images with Trivy, generate CycloneDX SBOMs, sign images with Cosign, and update GitOps deployment manifests without manual laptop builds.

#### Scenario: Release pipeline publishes signed immutable container images
- **WHEN** a release tag is pushed to `main`
- **THEN** `release.yml` publishes `sha-<git_sha>` images with attached CycloneDX SBOMs and Cosign signatures after passing Trivy CVE gates

### Requirement: S3 and Cloudflare R2 object storage backend for media
The system SHALL support private S3-compatible / Cloudflare R2 object storage via `django-storages[s3]` configured by environment variables (`MEDIA_STORAGE_BACKEND`, `AWS_STORAGE_BUCKET_NAME`, `AWS_S3_ENDPOINT_URL`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`), preserving `FileSystemStorage` + Nginx `X-Accel-Redirect` as the self-hosted fallback.

#### Scenario: Multi-replica Kubernetes pods share R2 object storage without RWX PVC bottlenecks
- **WHEN** `MEDIA_STORAGE_BACKEND=s3` is configured in production Kubernetes
- **THEN** uploaded item photos and thumbnails are stored in private S3/R2 buckets and served without blocking Gunicorn workers
