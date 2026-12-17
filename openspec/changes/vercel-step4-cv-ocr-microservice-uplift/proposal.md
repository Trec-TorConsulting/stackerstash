# Proposal

## Why

Vercel Serverless Functions enforce a `250 MB` unzipped bundle cap and `4.5 MB` request body limit, while Stacker Stash's `image_processing.py` (`4,537` LOC of OpenCV/NumPy/Pillow-HEIF) and `ocr.py` (`RapidOCR` + `onnxruntime`) exceed `300 MB` unzipped and deliver core visual accuracy across coins, 2×2 flips, graded slabs, paper currency, and trading cards. Step 4 extracts CV/OCR into a stateless, scale-to-zero Python microservice on Google Cloud Run (`$0/mo` free tier at early/medium volume) that reads/writes directly against Cloudflare R2 keys—eliminating Vercel bundle/body bottlenecks while strictly uplifting image quality, color accuracy, OCR recall, and capture UX.

## What Changes

- Extract `backend/apps/catalog/image_processing.py`, `backend/apps/catalog/image_io.py`, and `backend/apps/vision/ocr.py` into a dedicated stateless FastAPI service (`services/cv-ocr/`) deployed on **Google Cloud Run** (`min-instances=0` default free tier, `min-instances=1` toggle when warm latency warrants).
- Pre-bake `RapidOCR` ONNX model weights into the non-root slim Docker image for fast cold starts and zero runtime model downloads, with direct Cloudflare R2 object-key read/write (`POST /v1/process-image`, `POST /v1/ocr-and-barcodes`, `POST /v1/forensics`, `POST /v1/rotate`, `GET /healthz`) authenticated via Google Cloud Run IAM OIDC + HMAC-SHA256 replay-guarded signatures.
- Enforce a **Golden Visual & OCR Benchmark Gate** in CI across coins, 2×2 flips (including specular glare), PCGS/NGC/PMG/PSA/BGS/CGC/SGC slabs, paper banknotes, Goldbacks, bars, and cards asserting `>= 100%` parity on crop IoU/padding, tilt deskew, OCR cert/grade recall, QR decode rate, and anti-pic-of-a-pic forensics.
- Ship measurable **Image Quality & UX Uplifts**: high-clarity **AVIF + WebP + JPEG** fallback derivatives with Lanczos + detail-preserving sharpening, **sRGB ICC color-profile normalization** alongside strict `100%` EXIF/GPS/XMP/serial stripping, multi-angle QR/DataMatrix/1D barcode scanning, structured capture-quality telemetry (`glare_score`, `blur_score`, `crop_confidence`, `ocr_confidence`, `framing_guidance`) for Web/Mobile reticles, and an idempotent Inngest + Cloud Run R2 backfill workflow replacing `recrop_collection_photos`.

## Capabilities

### New Capabilities

- `cv-ocr-microservice`: Stateless scale-to-zero Python CV/OCR microservice on Google Cloud Run operating directly on authorized R2 object keys with IAM/HMAC security, decompression-bomb bounds, and cost-KPI autoscaling.

### Modified Capabilities

- `image-authenticity-and-quality-gate`: Add automated golden visual/OCR parity benchmarking, AVIF/WebP derivative generation, ICC color-preserving PII stripping, multi-format barcode/capture telemetry uplift, and R2-native idempotent backfill.

## Impact

- **New Service**: `services/cv-ocr/` (`Dockerfile`, `pyproject.toml`, FastAPI app, CV/OCR modules, golden benchmark tests).
- **TypeScript API (`api-ts/`) & Inngest**: Calls Cloud Run via OIDC + HMAC over R2 keys during photo finalize, `/api/v1/vision/identify`, rotation, and R2 photo backfill.
- **Web & Mobile Capture UX**: Receives structured `framing_guidance`, `glare_score`, and `blur_score` telemetry and loads sharper AVIF/WebP color-accurate vault thumbnails.
- **Cost KPI**: `$0/mo` under Google Cloud Run's always-free tier (`2M` requests, `180k` vCPU-s, `360k` GiB-s per month) with `min-instances=0`, bounded `max-instances`, and `$0` R2 internal reads/writes.
