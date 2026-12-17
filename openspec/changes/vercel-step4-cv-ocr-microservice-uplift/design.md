# Design

## Context

See `proposal.md` for motivation. `backend/apps/catalog/image_processing.py` (`4,537` LOC), `backend/apps/catalog/image_io.py`, and `backend/apps/vision/ocr.py` depend on `cv2` (`119 MB`), `onnxruntime` (`80 MB`), `numpy` (`24 MB`), `rapidocr-onnxruntime` (`16 MB`), `PIL` (`13 MB`), and `pillow-heif` (`12 MB`). Those libraries cannot fit inside Vercel's `250 MB` Python bundle cap, and high-res raw/HEIC photos exceed Vercel's `4.5 MB` request body cap. At the same time, image cropping, anti-glare/2×2 flip handling, slab OCR, and photo fidelity are core product differentiators that must **improve**, never regress.

## Goals / Non-Goals

**Goals:**
- Extract existing CV + OCR modules cleanly into `services/cv-ocr/` (FastAPI on Google Cloud Run) with `100%` algorithmic parity proven by a golden benchmark corpus.
- Eliminate double-hop byte transfers by having `services/cv-ocr/` read/write directly from private Cloudflare R2 keys (`api-ts/` sends small JSON metadata only).
- Deliver concrete quality & UX uplifts: AVIF + WebP + JPEG derivatives, wide-gamut Display P3 → sRGB color accuracy with zero EXIF/GPS PII, multi-angle QR/barcode decoding, capture-quality telemetry (`glare_score`, `blur_score`, `framing_guidance`), and an idempotent R2 backfill job.
- Stay at **$0/mo** on Google Cloud Run's always-free tier (`min-instances=0`) with a single env/flag toggle to `min-instances=1` if cold starts ever impact UX at scale.

**Non-Goals:**
- Rewriting OpenCV contour/deskew algorithms into Node.js or browser WASM.
- Running Vision LLM calls (`Gemini`, `OpenAI`, etc.) inside `services/cv-ocr/` (LLM orchestration stays in `api-ts/` + Inngest).

## Decisions

1. **Google Cloud Run (`services/cv-ocr/`) with Scale-to-Zero (`min-instances=0`)**
   - **Choice**: Package `services/cv-ocr/` as a lean Python 3.12 non-root container (`opencv-python-headless`, `rapidocr-onnxruntime`, `pillow`, `pillow-heif`, `boto3`, `fastapi`, `uvicorn`) deployed to Cloud Run (`us-central1`, 1–2 vCPU, 2 GiB RAM, `concurrency=4`, `min-instances=0`, `max-instances=5`).
   - **Rationale**: GCP's always-free tier provides `2M` requests, `180,000` vCPU-seconds, and `360,000` GiB-seconds per month (`$0/mo` for thousands of daily photo scans). Pre-baking RapidOCR ONNX models into the image and lazy-loading on first OCR call keeps cold starts ~1.5–3s.
   - **Upgrade path**: Flip `--min-instances=1` (~`$15–$25/mo`) only when active capture volume warrants sub-second p95 response without cold starts.

2. **R2 Key Passing + Dual Authentication (GCP IAM OIDC + HMAC-SHA256)**
   - **Choice**: Vercel (`api-ts/`) mints a GCP OIDC identity token (via Vercel OIDC federation or service account JWT) to invoke the private Cloud Run URL *and* signs the JSON payload with a shared HMAC-SHA256 secret + timestamp (`<= 300s`). Cloud Run validates workspace key prefix confinement before touching R2.
   - **Rationale**: Defense-in-depth ensures neither public internet callers nor compromised URLs can trigger CPU exhaustion or cross-tenant R2 reads.

3. **Graceful Cold-Start & Timeout Handling**
   - **Choice**: `POST /v1/process-image` runs with a `25s` deadline on synchronous photo finalize; if a slow batch or cold-start spike approaches timeout, `api-ts/` falls back to storing the validated source photo safely and queuing an Inngest `cv-ocr/process.deferred` step so the collector never loses an upload.

4. **Display P3 → sRGB Color Conversion Before Metadata Stripping**
   - **Choice**: Explicitly transform embedded ICC color profiles (`ImageCms.profileToProfile` to sRGB) before stripping EXIF/GPS/XMP/APP tags in `strip_image_metadata()`.
   - **Rationale**: Naive `strip_image_metadata()` drops ICC profiles from iPhone Display P3 HEICs, making warm copper/gold toning look flat; converting to sRGB first preserves true color *and* guarantees zero metadata leakage.

## Risks / Trade-offs

- **Risk**: Cloud Run cold starts (`~2–3s` first request after idle) feel sluggish during rapid coin-show scanning → **Mitigation**: Pre-bake ONNX weights, avoid importing `cv2`/`onnxruntime` until needed or optimize worker startup, pre-warm Cloud Run asynchronously when a collector opens `/scan` (`POST /api/v1/vision/warm` fire-and-forget), and toggle `min-instances=1` once paid subscribers cover `$20/mo`.
- **Risk**: AVIF encoding CPU time increases Cloud Run vCPU-seconds on large batches → **Mitigation**: Generate AVIF/WebP asynchronously or with tuned `speed=6` encoder preset, bounded to `<= 2048px` primary and `<= 512px` thumbnail.
- **Risk**: Subtle behavioral drift when extracting `image_processing.py` out of `backend/` → **Mitigation**: Keep `backend/` importing or sharing the exact same core package/tests during transition, and gate deploys on the golden visual/OCR benchmark corpus.

## Migration Plan

1. Extract `image_io.py`, `image_processing.py`, and `ocr.py` into `services/cv-ocr/` with `100%` pytest coverage and the golden visual/OCR benchmark corpus.
2. Add AVIF/WebP + sRGB ICC conversion + multi-angle barcode + capture telemetry uplifts, proving `>= 100%` parity and measurable quality improvement on the golden corpus.
3. Deploy `services/cv-ocr/` to Cloud Run (`min-instances=0`, private IAM ingress) with GCP billing alerts at `75%` of free-tier vCPU-s/GiB-s.
4. Wire `api-ts/` Slice D (`/api/v1/catalog/items/*/photos/finalize`, `/api/v1/vision/identify`, rotate, warm) and the Inngest R2 photo backfill workflow.
5. Run end-to-end capture tests across iPhone HEIC, Android, and desktop Web cameras before cutting over Slice D in Step 3.
