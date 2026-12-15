# Spec Delta

## ADDED Requirements

### Requirement: X-Accel media requires a shared volume
`FileSystemStorage` plus nginx `X-Accel-Redirect` SHALL be used only when the nginx process can read the media files from a mount that is the same data the backend wrote. Otherwise the deployment SHALL set `MEDIA_STORAGE_BACKEND=s3` and SHALL NOT set `USE_X_ACCEL_REDIRECT=true`. The internal alias MUST NOT be reachable as a public URL.

#### Scenario: Compose or single-host nginx shares the media mount
- **WHEN** nginx and the backend mount the same media directory and `USE_X_ACCEL_REDIRECT=true`
- **THEN** a valid signed media request is answered by nginx from the internal alias after Django authorizes it

#### Scenario: Kubernetes replicas without a shared mount use the bucket
- **WHEN** backend replicas do not share a media volume with nginx
- **THEN** the supported configuration is private S3-compatible or R2 storage, and X-Accel is left off
