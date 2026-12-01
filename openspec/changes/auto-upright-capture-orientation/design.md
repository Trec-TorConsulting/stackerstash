# Design

## Context

See proposal.md — Why. `process_item_image` already EXIF-transposes and deskews rectangles; `auto_orient_upright` uses Sobel typography anisotropy but is only invoked when `clean_cutout and shape_hint in ("note", "rect", None)`—**coins are skipped**. The 2019 cent reverse stayed ~90° rotated after circular cutout.

## Goals / Non-Goals

**Goals:**
- Make Obverse and Reverse land content-upright after cutout/crop for coins, cards, notes/slabs.
- Run orientation **after** subject isolation so background clutter does not dominate.
- Preserve manual rotate override.

**Non-Goals:**
- Arbitrary continuous-angle deskew for circular coins (stick to 90° multiples for coins).
- Client-only orientation without server authority (server remains source of truth for vault assets).
- Mandatory reprocess of entire historical media library in v1.

## Decisions

### 1. Apply upright pass for all relevant shape hints, including `coin`
- **Decision**: After cutout/crop (+ enhance), call a unified `ensure_content_upright(img, shape_hint=...)` for `coin`, `rect`, `slab`, `note`, and `None` when clean_cutout or auto_crop produced a subject-focused image.
- **Rationale**: Fixes the penny gap; keeps one choke point.

### 2. Coin strategy: OCR/legend + portrait heuristics on 4 rotations
- **Decision**: For circular coins, evaluate rotations `{0,90,180,270}` on the cutout:
  - Score readable horizontal Latin legends via OCR or stroke anisotropy (prefer `ONE CENT`, `LIBERTY`, `UNITED STATES OF AMERICA`, year digits sitting in expected bands).
  - Optional silhouette/portrait bias for bust coins (head upright).
  - Pick max score if margin above second-best exceeds a confidence threshold; else leave unchanged.
- **Alternatives**: Always Vision LLM for orientation (slow/costly); client accelerometer (doesn’t know “up” for the coin face).
- **Rationale**: Deterministic, fast, works offline in worker.

### 3. Cards / notes: keep/extend typography + aspect priors
- **Decision**: Cards prefer portrait with name/header band toward top (existing rect upright + aspect). Notes keep current `auto_orient_upright` / deskew path.
- **Rationale**: Reuse proven rectangle logic.

### 4. Order of operations
- **Decision**: EXIF → cutout/crop/deskew → **content upright** → encode/thumbnail.
- **Rationale**: Orientation on isolated subject is more reliable than full-frame desk mats.

### 5. Interaction with ID
- **Decision**: Orientation runs on photo upload processing; identify may still see client-normalized drafts, but vault persistence and post-upload ID/appraisal benefit. Optionally run the same helper before OCR in vision preprocess later—not required for v1 if upload path is fixed first.

## Risks / Trade-offs

- [Wrong 180° flip on ambiguous reverses] → Mitigation: confidence margin; manual rotate remains.
- [OCR cost/latency per upload] → Mitigation: tiny resized gray ROI; skip OCR if anisotropy already decisive.
- [Square coin canvases hide “which way is up”] → Mitigation: rely on legend/portrait scores, not frame aspect.

## Migration Plan

1. Implement + unit tests with synthetic rotated cent/card fixtures → PR → merge → K3s deploy.
2. Users re-scan affected items; optional later `recrop`/reorient management command out of scope unless cheap to add.

## Open Questions

- None blocking for specs/tasks; exact scoring weights tuned in tests.
