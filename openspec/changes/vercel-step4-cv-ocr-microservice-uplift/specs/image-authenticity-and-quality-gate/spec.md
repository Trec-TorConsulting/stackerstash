# Spec Delta

## ADDED Requirements

### Requirement: Zero-regression golden visual and OCR benchmark gate
CI SHALL execute an automated benchmark suite against a curated golden corpus (raw US/world coins, 2×2 flips with mylar glare, PCGS/NGC/PMG/PSA/BGS/CGC/SGC slabs, banknotes, Goldbacks, bars, trading cards, dark/textured mats, tilted/sideways shots) asserting `>= 100%` parity in crop padding (`5%`–`8%`), deskew alignment, OCR cert/grade recall, QR decode rate, and anti-pic-of-a-pic forensics before any `services/cv-ocr/` change deploys.

#### Scenario: Regression in coin crop or slab OCR blocks deployment
- **WHEN** a change to `services/cv-ocr/` degrades crop padding/IoU, deskew angle accuracy, or slab cert OCR recall below the golden baseline
- **THEN** the CI benchmark fails and blocks deployment to Cloud Run

### Requirement: Multi-format AVIF and WebP derivatives with detail-preserving sharpening
Image processing SHALL generate crisp, retina-ready **AVIF** and **WebP** derivatives (with **JPEG** fallback for legacy/marketplace consumers) using high-quality Lanczos resampling and subtle detail-preserving sharpening tuned for fine coin relief and banknote micro-print without introducing halo artifacts.

#### Scenario: Processed vault photo serves crisp AVIF and WebP variants
- **WHEN** a collector finalizes a coin, slab, or banknote upload
- **THEN** `services/cv-ocr/` writes primary and thumbnail AVIF/WebP assets (plus JPEG fallback) with sharper surface detail and smaller byte size than baseline JPEG-only output

### Requirement: Color-accurate sRGB normalization with strict EXIF and GPS stripping
While stripping `100%` of EXIF, GPS location, XMP, and camera serial metadata from all stored images and derivatives, the pipeline SHALL convert embedded wide-gamut (e.g., Display P3) profiles cleanly to **sRGB** before stripping metadata so gold, copper, and toned coin colors render identically across iOS, Android, and desktop browsers.

#### Scenario: Wide-gamut iPhone coin photo preserves color accuracy with zero PII tags
- **WHEN** an iPhone captures a Display P3 HEIC photo containing GPS coordinates and camera serial metadata
- **THEN** stored assets contain zero EXIF/GPS/XMP PII tags while matching sRGB-converted color appearance without washed-out copper or gold tones

### Requirement: Multi-angle barcode scanning and real-time capture guidance telemetry
`services/cv-ocr/` SHALL run multi-orientation (`0°`/`90°`/`180°`/`270°` and contrast-enhanced) QR/barcode detection for slab labels and return structured capture diagnostics (`glare_score`, `blur_score`, `crop_confidence`, `ocr_confidence`, `framing_guidance`) so Web and Mobile capture UIs guide collectors to sharper first-shot scans.

#### Scenario: Rotated slab QR code and glare diagnostic guide collector UX
- **WHEN** a collector scans a tilted or slightly glaring PCGS/NGC slab
- **THEN** multi-angle decode extracts the cert number and returns structured `glare_score`/`framing_guidance` telemetry alongside the processed image

### Requirement: Idempotent R2 backfill pipeline for existing collection photos
An Inngest-orchestrated backfill workflow invoking `services/cv-ocr/` SHALL replace the local-disk `recrop_collection_photos` management command, supporting `--dry-run`, original-asset key retention for safe rollback, and `width`/`height`/derivative metadata updates across R2-stored `ItemPhoto` records.

#### Scenario: Operator upgrades existing vault photos safely on R2
- **WHEN** an operator triggers the R2 photo backfill workflow first in dry-run mode and then in apply mode
- **THEN** dry-run reports candidate photos without mutating R2 or Neon rows, and apply mode retains original backup keys while upgrading stored crops and dimensions
