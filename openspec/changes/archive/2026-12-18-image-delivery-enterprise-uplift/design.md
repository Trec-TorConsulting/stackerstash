# Design

## Context
Today: one 720px WebP thumbnail (`ItemPhoto.thumbnail`) plus a 2048px WebP original, signed URLs re-signed hourly and served via Django (`serve_media`) with `private, max-age=3600`. Production storage is S3-compatible. Mobile uses expo-image with memory-disk caching keyed by full URL. See proposal.md for motivation.

## Goals / Non-Goals
**Goals:** small, correct variants; cache keyed by asset not signature; slow-link usability; resilient uploads; additive API.
**Non-Goals:** AVIF tier, on-demand resizing proxy, video, changing the vision/OCR image pipeline.

## Decisions
1. **Pre-generated variants (320/720/1080) + tiny placeholder at upload**, stored beside the original, recorded in a JSON field (`variants`: size→path/bytes/dims) and `placeholder` (data URI/blurhash string). Chosen over on-demand resizing: no runtime dependency, simple CDN caching. Alternative: CDN image proxy (rejected for now: cost, vendor lock).
2. **Stable cache identity:** include a content-version token in the object path (e.g. `…/<photo>/<variant>-<hash8>.webp`) so the path is immutable; the signature stays only as access control. Clients derive cache keys by stripping the `/media/s/<exp>/<sig>/` prefix (web SW and expo-image `cacheKey`). Responses: `Cache-Control: private, max-age=31536000, immutable` and ETag.
3. **S3 delivery:** `serve_media` verifies the signature then 302s to a presigned/CDN URL with long-lived caching headers set at object put time (`Cache-Control` metadata). Optional CDN base URL via config.
4. **Additive API:** keep `thumbnail_url`/`primary_thumbnail_url`; add `variants` and `placeholder`. Old clients keep working.
5. **Client selection:** helper picks variant from rendered width × DPR; data-saver caps at 720.
6. **Uploads:** `Idempotency-Key` header stored with a unique constraint; mobile durable queue (persisted via AsyncStorage/SQLite) with NetInfo-triggered resume. True chunked resumable (tus) is deferred: with a ≤2MB payload, whole-file retry is sufficient.
7. **Failure isolation:** variant generation wrapped so it never fails the save; metrics via existing `/metrics`.

## Risks / Trade-offs
- Storage +~3 small files/photo → bounded (variants total well under original size).
- Backfill load on S3 → rate-limited, resumable, off-peak.
- Cache-identity change could break signed-URL tests/clients → ship additive, migrate clients, keep legacy paths valid.
- Long immutable caching of private content → `private` directive, path versioning on edit, workspace key rotation still invalidates via signature.

## Migration Plan
1. Migration + variant generation (flag off) → 2. backfill → 3. API fields → 4. web/mobile adopt → 5. enable immutable headers/CDN → rollback: flag off; legacy `thumbnail_url` remains.

## Open Questions
- CDN vendor and domain (deferrable; config-driven).
