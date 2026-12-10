# Spec Delta

## MODIFIED Requirements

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

## REMOVED Requirements

### Requirement: Production media is not publicly served yet
**Reason:** Replaced by the requirement that production media is served off the Gunicorn worker. The old name described a gap; the replacement is the launch behavior.
**Migration:** Implement `Production media is served off the Gunicorn worker`.

## ADDED Requirements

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
