# k3s-deployment

## Purpose

Production for `stackerstash.com` is already installed on the HomeLab K3S cluster. Local work stays in this repo. A cluster rollout uses the homelab chart, not `deploy/chart/`.

## Requirements

### Requirement: Local development stays off the cluster database
Local development SHALL use Docker Compose or the backend virtualenv plus the Vite dev server. Local Django SHALL use SQLite when `DATABASE_URL` is unset. Local work MUST NOT point `DATABASE_URL` at `postgresql.postgresql.svc.cluster.local`.

#### Scenario: Developer runs the app on the Mac
- **WHEN** a developer starts the backend with `manage.py runserver` and no `DATABASE_URL`
- **THEN** Django uses the local SQLite file and does not connect to the cluster Postgres role `stackerstash`

### Requirement: Live Helm release
The applied release SHALL be Helm release `stackerstash` in namespace `stackerstash`, chart `~/Projects/Personal/HomeLab-Redo/stackerstash`. Operators MUST NOT `helm upgrade` that release from this repo's `deploy/chart/`.

#### Scenario: Deploy from this repository
- **WHEN** an operator rolls a new image to production
- **THEN** they build from this repo and run `helm upgrade --install stackerstash ~/Projects/Personal/HomeLab-Redo/stackerstash -n stackerstash`

#### Scenario: Product chart is not the live chart
- **WHEN** someone inspects `deploy/chart/values.yaml`
- **THEN** it still targets `traefik/traefik-gateway`, `registry.homelab.local`, and `redis.redis.svc`, and it is not applied

### Requirement: Images and registry
Backend and frontend images SHALL be built from the pinned non-root Dockerfiles. The live HomeLab chart SHALL pin bumped release tags in `values.yaml` (SemVer `$TAG`, `sha-<git_sha>`, or `@sha256:` digest) and upgrade with `--rollback-on-failure`. `deploy/chart/` SHALL stay a linted sketch. Production MUST NOT roll on an unbumped floating tag.

#### Scenario: Frontend container runs as non-root on unprivileged port
- **WHEN** `frontend` is built from `frontend/Dockerfile` and deployed to Kubernetes
- **THEN** the container runs as non-root UID `101` listening on port `8080` with `readOnlyRootFilesystem: true` and `emptyDir` mounts for `/var/cache/nginx` and `/var/run`

#### Scenario: Image push from the product checkout
- **WHEN** a developer builds both Dockerfiles for `linux/amd64` and `linux/arm64`
- **THEN** both tags on `registry.maddscientist.com` include amd64 and arm64 manifests, and the new version is written into `HomeLab-Redo/stackerstash/values.yaml` before `helm upgrade`

#### Scenario: Buildx cannot reach the registry VIP
- **WHEN** `docker buildx --push` cannot connect to `192.168.4.7:443`
- **THEN** the operator exports an OCI archive and pushes it with `skopeo` from the Mac

#### Scenario: Release recipe uses bumped tags and Helm 4 rollback
- **WHEN** an operator reads the product README deploy steps
- **THEN** those steps bump `$TAG` in `HomeLab-Redo/stackerstash/values.yaml`, run `helm upgrade` with `--rollback-on-failure`, and do not tell them to `helm upgrade` this repo's `deploy/chart/`

### Requirement: Check Colima before image builds
Before building or pushing an image from the Mac, the operator SHALL run `colima list` and `colima status` and SHALL confirm the VM that owns `DOCKER_HOST` is running.

The default Colima profile is an aarch64 VM (`vmType: vz`, `rosetta: true`). Host binfmt `rosetta` is enabled and `qemu-x86_64` is disabled. `linux/arm64` builds SHALL run natively on that VM. `linux/amd64` builds SHALL use the default Docker driver (`docker buildx build --builder default --platform linux/amd64`) so Rosetta translates x86_64. Operators MUST NOT build amd64 with the `multiarch` buildx builder, or any builder that executes `/dev/.buildkit_qemu_emulator`. `uv` segfaults under that emulator, and backend pods schedule onto amd64 nodes (`node07`–`node09`).

After both platform tags exist, the operator SHALL publish one multi-arch tag with `docker buildx imagetools create` before `helm upgrade`.

#### Scenario: Colima is inspected before a rollout build
- **WHEN** an operator is about to build a backend or frontend image for the cluster
- **THEN** they run `colima list` and `colima status` first, and they start the build only when the default profile is running, its arch is aarch64, and Rosetta is enabled

#### Scenario: amd64 build does not use the multiarch QEMU builder
- **WHEN** a developer builds `linux/amd64`
- **THEN** the build uses `--builder default` and does not select the `multiarch` buildx builder

#### Scenario: Both platforms are published before upgrade
- **WHEN** the arm64 and amd64 pushes finish
- **THEN** `registry.maddscientist.com` has both manifests on the release tag before `helm upgrade`

### Requirement: Gateway, hosts, and TLS
The system SHALL configure `Certificate` and `HTTPRoute` for both `stackerstash.com` and `www.stackerstash.com` (with 301 HTTP-to-HTTPS and `www`-to-apex canonical redirects), restrict `/super-admin` to internal/VPN or Zero-Trust policy rather than open public ingress, and remove `/healthz` and `/readyz` from the public `HTTPRoute`.

#### Scenario: Public internet cannot reach /super-admin or raw /readyz diagnostics
- **WHEN** an unauthenticated external client requests `/super-admin` or `/readyz` over the public Gateway
- **THEN** `/super-admin` is blocked by Gateway/Zero-Trust policy, and `/readyz` is internal-only and sanitizes error details when `DEBUG=False`

#### Scenario: HTTPS request for the apex host
- **WHEN** a client requests `https://stackerstash.com/`
- **THEN** the Gateway presents `stackerstash-tls` and routes `/` to the frontend and `/api` to the backend

#### Scenario: Gateway routes SPA admin portal to frontend and Django super-admin to backend
- **WHEN** a client requests `https://stackerstash.com/admin` or `https://stackerstash.com/super-admin/`
- **THEN** `/admin` is served by `stackerstash-frontend` (the React Global Admin Portal SPA) and `/super-admin/` is routed to `stackerstash-backend` (Django Admin)

#### Scenario: Gateway can read the TLS Secret
- **WHEN** the Certificate Secret exists in namespace `stackerstash`
- **THEN** `traefik/gateway.yaml` lists it in `certificateRefs` and a `ReferenceGrant` allows the `kube-system` Gateway to read it

### Requirement: Postgres and Redis
The system SHALL source `DATABASE_URL` and `REDIS_URL` exclusively from `stackerstash-secrets` (never hardcoded in `deploy/chart/values.yaml` or overwritten by `env:` blocks), enforce PostgreSQL TLS (`sslmode=require` or `verify-full`) and Redis authentication + TLS (`rediss://`), and configure `docker-compose.yml` with `env_file: [.env]`, `stackerstash-backend` network alias, one-shot migration gating, `service_healthy` dependencies, `--timeout 120`, and Redis password auth.

#### Scenario: Helm chart does not overwrite Secret credentials with changeme defaults
- **WHEN** `deploy/chart/` templates are rendered
- **THEN** `values.yaml` contains no plaintext `DATABASE_URL`/`REDIS_URL` credentials and Pod `env:` blocks do not override `envFrom.secretRef`

#### Scenario: Local Docker Compose boots cleanly on first run
- **WHEN** an operator runs `cp .env.example .env && docker compose up --build`
- **THEN** Nginx resolves `stackerstash-backend:8000`, migrations complete before `backend`/`worker`/`beat` start, and `backend` enforces `--timeout 120`

#### Scenario: Backend readiness checks its own database
- **WHEN** the readiness probe calls `/readyz` and Postgres or Redis is unreachable
- **THEN** the endpoint returns HTTP 503

### Requirement: Runtime secret and probes
The system SHALL enforce Kubernetes `restricted` Pod Security `securityContext` (`runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem: true`, `capabilities: { drop: ["ALL"] }`, `seccompProfile: { type: RuntimeDefault }`, `automountServiceAccountToken: false`) across all workloads, define `startupProbe`, `livenessProbe`, and `readinessProbe` on `backend` (with explicit `Host` header), `frontend`, `worker`, and `beat`, and enforce default-deny ingress/egress `NetworkPolicy` manifests.

#### Scenario: Backend probes pass with strict ALLOWED_HOSTS and NetworkPolicy isolation
- **WHEN** `DJANGO_ALLOWED_HOSTS=stackerstash.com` is active in Kubernetes
- **THEN** kubelet probes include `Host: stackerstash.com`, all containers run non-root with `ALL` capabilities dropped, and `NetworkPolicy` restricts egress to Postgres, Redis, DNS, and HTTPS

#### Scenario: Rollout without printing credentials
- **WHEN** an operator upgrades the release
- **THEN** the existing Secret is reused and the Secret values are not written into git or Helm values

### Requirement: Workloads and storage
The system SHALL execute database migrations via a Helm `pre-upgrade,pre-install` `Job` hook (instead of concurrent `initContainers: migrate`), run Celery Beat with `strategy.type: Recreate`, right-size `backend`/`worker` memory limits (`1Gi`–`2Gi`) with Gunicorn `--max-requests`, configure `PodDisruptionBudget` (`minAvailable: 1`), `HorizontalPodAutoscaler`, and `topologySpreadConstraints`, and protect self-hosted PVCs with `"helm.sh/resource-policy": "keep"`.

#### Scenario: Rolling upgrade does not race migrations or double-fire Beat
- **WHEN** a Helm upgrade rolls out new `backend`, `worker`, and `beat` pods
- **THEN** the pre-upgrade migration `Job` completes before new pods start, `beat` recreates cleanly without duplicate schedules, and `PodDisruptionBudget` maintains availability

#### Scenario: Spot refresh process is running
- **WHEN** the release is healthy
- **THEN** `stackerstash-beat` is Ready and the five workloads (backend, worker, beat, frontend, Redis) are Running

### Requirement: Production media is served off the Gunicorn worker
Production SHALL NOT stream media with `django.views.static.serve`. S3 mode SHALL authorize the signature and redirect to private object storage. X-Accel SHALL be used only when nginx has an internal `/_internal_media/` location and a shared read-only media mount. Otherwise production SHALL use object storage.

#### Scenario: Object storage redirect does not occupy a worker for the bytes
- **WHEN** `MEDIA_STORAGE_BACKEND=s3` and a client requests a valid signed `/media/s/...` path
- **THEN** Django checks the signature and responds with a redirect to the object URL instead of reading the file into the response body

#### Scenario: X-Accel without a shared volume is not the production path
- **WHEN** frontend nginx and the backend do not mount the same media volume
- **THEN** production uses object storage, and nginx is not expected to alias `/_internal_media/` to a backend-local disk

#### Scenario: Shared-volume X-Accel stays internal
- **WHEN** `USE_X_ACCEL_REDIRECT=true` and nginx has the media mount
- **THEN** `location /_internal_media/` is marked `internal` and an unsigned request for that location is not served from the public server

#### Scenario: Debug stays off in production
- **WHEN** the cluster Secret sets `DJANGO_DEBUG=false`
- **THEN** the site stays in production mode and `/media` is not served by the Django debug static helper
