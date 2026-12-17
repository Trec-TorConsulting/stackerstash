# Spec Delta

## Purpose

Defines the stateless, scale-to-zero Python FastAPI computer-vision and OCR microservice (`services/cv-ocr/`) deployed on Google Cloud Run, operating securely on Cloudflare R2 object keys without hitting Vercel bundle or payload limits.

## ADDED Requirements

### Requirement: Stateless R2-key CV and OCR service endpoints
`services/cv-ocr/` SHALL expose `POST /v1/process-image`, `POST /v1/ocr-and-barcodes`, `POST /v1/forensics`, `POST /v1/rotate`, and `GET /healthz`, reading source photos directly from private Cloudflare R2 staging/workspace object keys and writing processed derivatives back to R2 without passing `> 4.5 MB` image payloads through Vercel Functions.

#### Scenario: High-res photo processes directly via R2 object keys
- **WHEN** `api-ts/` invokes `POST /v1/process-image` with an authorized R2 source key and destination prefix
- **THEN** `services/cv-ocr/` fetches the `<= 25 MB` object from R2, runs full OpenCV deskew/isolation/enhancement, writes processed derivatives to R2, and returns dimensions, quality telemetry, and object keys

### Requirement: Dual-layer IAM and HMAC service authentication with key confinement
Every processing endpoint on `services/cv-ocr/` SHALL enforce Google Cloud Run IAM OIDC authentication plus an HMAC-SHA256 request signature with timestamp replay window (`<= 300s`), and SHALL reject any R2 object key containing traversal sequences or falling outside `staging/<ws_id>/...` or `workspaces/<ws_id>/...` with HTTP `403`.

#### Scenario: Unauthenticated or cross-workspace key request rejected
- **WHEN** a request arrives without a valid OIDC + HMAC signature or specifies an R2 key outside the authorized workspace prefix
- **THEN** `services/cv-ocr/` rejects the request with HTTP `401` or `403` before reading or writing any R2 object

### Requirement: Baked ONNX models, decompression-bomb bounds, and scale-to-zero cost controls
The `services/cv-ocr/` container SHALL run as non-root with `RapidOCR` ONNX model weights pre-baked into the image layer, enforce `safe_open_image()` (`25_000_000` max pixels, aspect ratio `<= 12.0`, hardened `pillow_heif` options) and bounded CPU deadlines, and deploy with `min-instances=0` (free-tier `$0/mo` default) and bounded `max-instances` + GCP budget alerts.

#### Scenario: Cold-start container runs OCR offline from baked weights and scales to zero
- **WHEN** Cloud Run scales from `0` to `1` on an OCR request
- **THEN** `RapidOCR` initializes from container-local weights without outbound model downloads, rejects decompression bombs with HTTP `400`, and scales back to `0` after idle timeout
