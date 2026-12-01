# Design

## Context

See `proposal.md` for motivation. Today items carry `sort_category` + `sort_subcategory` (`backend/apps/catalog/models.py`) filled by `auto_sort.py` (already maps Geiger/Valcambi mint aliases). Capture UX lives in native `GuidedScanScreen` + `cameraMetrics` and PWA guided camera; intake already calls `/vision/identify` from `IntakeReviewScreen`. Cutouts are centralized in `image_processing.py` behind `shape_hint` and graded dual extract. Specs for this change live under `specs/*/spec.md`.

## Goals / Non-Goals

**Goals:**
- Durable hierarchical taxonomy with seed + grow-on-ID, migration from `sort_*`, and path filter APIs.
- Soft-assist (green + haptic) and on-green piece ID → best-of-both intake prefill on Native and PWA.
- CoinSnap-quality cutout matrix for every covered type, including premium bullion brand legibility.

**Non-Goals:**
- Guided / Auto-Snap lock perfection.
- Auto-creating vault items from identify.
- Continuous always-on video ID streaming.
- Hand-authoring every possible leaf (country/team/year) before first identify; structure and seed roots are required, leaves may grow.

## Decisions

### 1. Taxonomy storage: adjacency list + materialized path on items
- **Choice:** `TaxonomyNode(id, parent, slug, name, kind)` table + `CollectionItem.taxonomy_node` FK (nullable during migration) and cached `taxonomy_path` string (`Coins/World/Mexico/...`) for prefix filters. Dual-write `sort_category` / `sort_subcategory` from the first two path segments for compatibility during rollout.
- **Why:** Prefix SQL filters and nested UI without recursive CTEs on every list; keep existing sort indexes usable.
- **Alternatives:** JSON path array only (weaker integrity); single string without node table (harder rename/move); full closure table (heavier than needed now).

### 2. Seed vs grow
- **Choice:** Ship seed for all Main roots and first-level branches (Goldback, Silverback, World, Flip-2x2, Frack, Trading, major sports/franchises, premium mints). Country/team/year/mint children created when identify returns grounded segments.
- **Why:** Meets “full depth structure” without blocking ship on encyclopedic seed files.
- **Alternatives:** Fully static world ISO list at migrate time (acceptable add-on for World countries if cheap); no grow (fails ID of uncommon countries).

### 3. Soft-assist shared gate module
- **Choice:** Extract readiness evaluation to a shared package used by native and PWA (`cameraMetrics`-equivalent), emitting `{ready, reasons[]}`. Green + one haptic on rising edge of `ready`; on-green ID after N consecutive ready ticks (~300–600ms).
- **Why:** Spec parity; PWA can poll stills into the same gate function.
- **Alternatives:** Separate native/PWA heuristics (drifts); require Guided for green (rejected by product).

### 4. On-green identify uses existing `/vision/identify`
- **Choice:** Downscaled JPEG still → existing cascade; extend response with `taxonomy_path` suggestion + field confidences. Session holds Front and Back identify payloads; merge client-side or via a small merge helper on the server when both faces are posted together.
- **Why:** Reuse grounding/OCR/barcode rules; avoid a second AI pipeline.
- **Alternatives:** Continuous video stream (cost/privacy); shutter-only ID (weaker viewfinder feedback).

### 5. Best-of-both merge rules
- **Choice:** Per-field winner by confidence; cert/barcode/OCR label fields prefer the face that produced them; ties or near-ties → conflict list for intake UI. Never auto-save item.
- **Why:** Slabs/cards/Frack need both faces; matches locked product decision.

### 6. Cutout matrix by taxonomy/shape_hint
- **Choice:** Map taxonomy branch → default `shape_hint` and cutout mode (coin circle; note deskew; rect card/Frack/graded-card-slab; bar; graded coin dual extract; flip → coin primary). Premium bars/rounds: prefer outer rect that retains stamps (reject over-tight inner logos).
- **Why:** One upload path; quality gates testable per type.

### 7. PWA camera limitation boundary
- **Choice:** Same UX contracts; PWA may use 2–4 Hz still analysis instead of continuous video. Document as implementation detail, not a feature fork.

## Risks / Trade-offs

- [Deep taxonomy UX complexity] → Seed sensible defaults; progressive disclosure in browse; keep search full-text.
- [On-green ID API cost/latency] → Downscale stills; debounce; cache by image hash; skip repeat while subject unchanged.
- [Migration mistakes on sort_*] → Dry-run mapping report; dual-write; keep legacy filters until clients migrate.
- [Cutout regressions on edge types] → Fixture matrix in tests before deploy; feature flag clean-cutout per shape if needed.
- [False taxonomy growth] → Require grounded evidence before create-node.

## Migration Plan

1. Add taxonomy tables + item FK; seed roots/branches; backfill paths from `sort_*` + title heuristics.
2. Dual-write path and legacy sort fields; ship API path filter alongside old filters.
3. Roll out soft-assist + on-green ID behind client version checks; merge prefill on intake.
4. Expand cutout fixtures/tests per type; deploy backend image; clients next.
5. Rollback: keep legacy sort columns authoritative if path FK null; disable on-green ID client-side without schema rollback.

## Open Questions

- Exact steady-window ms and downscale resolution for on-green stills (tune in implementation against battery/latency).
- Whether World country seed includes full ISO-3166 at migrate or grow-only (either satisfies specs if World parent exists).
