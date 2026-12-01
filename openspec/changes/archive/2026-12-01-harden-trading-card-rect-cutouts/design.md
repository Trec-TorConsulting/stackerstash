# Design

## Context

See proposal.md — Why. Production evidence: Pokémon **Inteleon Vmax** obverse stored as `551×352` landscape text-panel cutout while reverse and the Score football card framed correctly. Current path: mobile sends `shape_hint=rect` + clean cutout → `detect_card_rectangle` → `_best_card_rect_from_contours` scores `sqrt(area) * extent * edge_coverage * touch_penalty` → `extract_rectangular_cutout`. Inner TCG panels often win because edge coverage dominates area.

## Goals / Non-Goals

**Goals:**
- Make `shape_hint=rect` / trading-card cutouts prefer the outer physical card.
- Keep slab/assay-card detection working (outer holder, not embedded coin alone — already handled elsewhere).
- Add a deterministic regression fixture for “card with strong inner panel.”

**Non-Goals:**
- Reworking coin circle detection or note homography.
- Reprocessing historical bad vault photos automatically.
- Changing Guided camera UX (owned by `native-subject-aware-guided-autosnap`).
- New API fields.

## Decisions

### 1. Rank candidates with card-aware priors instead of single best edge score
- **Decision**: Collect top-N rectangle candidates from existing edge passes; rescore with:
  - stronger area weight (prefer `area` or `area^0.75` over `sqrt(area)` for `rect`/`slab`)
  - aspect prior: portrait ~0.64–0.78 (TCG 2.5∶3.5) and near-square slab band get boosts; strong penalty for landscape insets when any qualifying portrait outer exists
  - minimum area floor vs largest candidate (e.g. reject winners `< ~45–55%` of largest high-quality candidate area unless aspect is slab-like)
- **Alternatives**: Always take largest contour (rejects valid tight crops on busy mats); ML segmentation (heavier, slower, harder to test).
- **Rationale**: Fixes TCG failure mode with pure geometry and keeps testability.

### 2. Keep GrabCut as fallback only
- **Decision**: If no outer candidate survives priors, fall back to existing guarded GrabCut + rectangular subject path rather than accepting a small inset.
- **Rationale**: Better to keep more context than permanently clip name/art.

### 3. Regression fixture over production rescan automation
- **Decision**: Synthesize an RGB image: dark desk + portrait rounded card + high-contrast landscape inner panel; assert cutout aspect stays portrait and height includes the “art” band above the panel.
- **Rationale**: Originals are not retained server-side; synthetic fixtures are stable in CI.

## Risks / Trade-offs

- [Over-prefer portrait] → Oversized mats with portrait texture could win → Mitigation: retain edge-support minimums and center-distance / border-margin checks already used in contour scoring.
- [Assay cards / landscape certificates] → Mitigation: apply strongest landscape penalties only when `shape_hint=rect` and a competing portrait candidate exists; `note` / wide currency paths unchanged.
- [Slightly slower detection] → Top-N rescoring is cheap vs GrabCut; keep work image ≤560px as today.

## Migration Plan

1. Land tests + scoring changes on a feature branch → PR → merge to `main`.
2. Deploy backend to HomeLab K3s (`stackerstash` namespace) so new uploads get the fix.
3. Users re-scan affected cards (Inteleon front); no DB migration.

## Open Questions

- None blocking: landscape sports cards / horizontal memorabilia can remain supported when no better portrait outer candidate exists.
