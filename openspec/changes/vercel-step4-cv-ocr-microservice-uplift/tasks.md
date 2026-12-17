# Tasks

## 1. Extract Stateless `services/cv-ocr/` FastAPI Service

- [ ] 1.1 Create `services/cv-ocr/` (`pyproject.toml`, non-root `Dockerfile` with baked `RapidOCR` ONNX weights, `app/main.py`) extracting `image_io.py`, `image_processing.py`, and `ocr.py` verbatim with R2 `boto3` key read/write adapters; verify local Docker container boots and `/healthz` returns `200` offline without downloading weights.
- [ ] 1.2 Implement `POST /v1/process-image`, `POST /v1/ocr-and-barcodes`, `POST /v1/forensics`, and `POST /v1/rotate` with Google OIDC + HMAC-SHA256 replay-guarded auth, workspace R2 key confinement (`staging/<ws_id>/...` and `workspaces/<ws_id>/...`), and `safe_open_image()` decompression-bomb limits; verify pytest suite covers auth rejection, traversal rejection, and happy paths at `100%` coverage.

## 2. Golden Visual & OCR Benchmark Corpus

- [ ] 2.1 Assemble an automated golden benchmark corpus in `services/cv-ocr/tests/golden/` covering raw coins, 2×2 flips with mylar glare hotspots, PCGS/NGC/PMG/PSA/BGS/CGC/SGC slabs, banknotes, Goldbacks, bars, trading cards, dark/textured mats, and tilted/sideways shots; verify baseline metrics (crop padding `5%`–`8%`, deskew accuracy, OCR cert/grade recall, QR decode, anti-pic-of-a-pic flags) are recorded and reproducible.
- [ ] 2.2 Add CI gate executing the golden benchmark on every `services/cv-ocr/` PR and failing on any parity regression; verify CI benchmark passes cleanly.

## 3. Image Quality & Collector UX Uplifts

- [ ] 3.1 Implement Display P3 / wide-gamut ICC → sRGB color conversion inside `strip_image_metadata()` prior to stripping `100%` of EXIF, GPS, XMP, and camera serial metadata; verify automated tests assert zero residual PII tags and accurate sRGB pixel conversion on wide-gamut HEIC fixtures.
- [ ] 3.2 Generate crisp AVIF + WebP + JPEG fallback primary/thumbnail derivatives with Lanczos resampling and detail-preserving sharpening; verify decoded dimensions, visual quality SSIM/sharpness checks, and reduced byte sizes on the golden corpus.
- [ ] 3.3 Upgrade barcode/OCR extraction with multi-orientation (`0°`/`90°`/`180°`/`270°`) QR/DataMatrix/1D decoding and structured capture telemetry (`glare_score`, `blur_score`, `crop_confidence`, `ocr_confidence`, `framing_guidance`); verify Web/Mobile capture UI consumes guidance telemetry gracefully without breaking legacy clients.

## 4. Cloud Run Deployment, Cold-Start Tuning & Cost Guardrails

- [ ] 4.1 Deploy `services/cv-ocr/` to Google Cloud Run (`min-instances=0`, `max-instances=5`, 2 GiB RAM, private IAM ingress) with Vercel -> GCP OIDC federation and `75%` free-tier billing/quota alerts; verify live Cloud Run cold-start latency and warm `/scan` pre-warm hook.
- [ ] 4.2 Wire `api-ts/` Slice D photo finalize, `/api/v1/vision/identify`, rotation, and deferred Inngest fallback into Cloud Run, plus the idempotent R2 photo backfill Inngest workflow (`--dry-run` + original key backup); verify `18 MB` HEIC upload, 2×2 flip, slab OCR, and dry-run backfill pass end-to-end across Web and Mobile.
