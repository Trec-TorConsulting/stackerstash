# Design

## Context

See proposal.md — Why. Production re-scan `f4f1a045-…` (after porthole fix): four photos exist, but `SLAB_*` are 1536×2048 full-frame opaque (aspect 0.75), and coin faces are wrong 512×512 circles.

`_detect_dark_backdrop_holder_bounds` intentionally rejects carbon-fiber borders (`near_black_frac` requires border < 18). Small holders on that mat therefore miss the dark-backdrop path; card/quad detection often misses too; recovery then accepts any portrait full frame because `rh >= rw * 1.05`.

## Goals / Non-Goals

**Goals:**

- Tight rectangular isolation of graded holders on carbon/dark mats.
- Reject full-frame opaque “slab” recovery.
- Prefer holder-only over garbage coin circles.

**Non-Goals:**

- Changing live camera reticles.
- Recropping existing items automatically.
- Studio near-black backdrop path behavior for true black seamless.

## Decisions

### 1. Carbon/dark-mat luminance AABB for slabs

Add a mat-aware bounds detector (or relax/extend the existing dark-backdrop path) that:

- Treats border reference as dark textured desk (percentile of border luma), not only near-black.
- Thresholds brighter holder plastic/label as foreground.
- Requires portrait holder aspect (~0.46–0.68), minimum area fraction (~0.04–0.55 of frame), and rejects near-full-frame bounds.

Wire it into `_isolate_rectangular_holder` before/alongside the studio path for `shape_hint=slab`.

**Why:** Guam failure is specifically carbon mat, which the studio path excludes by design.

**Alternatives:** Only fix upload acceptance — would still leave dual extract without a real holder layer.

### 2. `_is_tight_slab_cutout` acceptance gate

Shared helper used by dual extract keep/recovery and upload recovery:

- Opaque fill of frame must not be ~1.0 (require transparent margin or subject bbox area ≪ frame).
- Subject bbox aspect in holder band (or elongated portrait after upright).
- Reject phone full-bleed 3:4 / 4:3 with no alpha.

### 3. Drop unsafe coin when holder is kept

If holder cutout is kept/recovered and coin fails window-size / porthole / salience checks, return `(None, slab)` instead of `(bad_coin, slab)`.

## Risks / Trade-offs

- [Risk] Mat detector grabs bright glare patches → Mitigation: aspect + area + solidity gates; prefer label+window silhouette.
- [Risk] Holder-only items look “missing” a coin thumb → Mitigation: vault already prefers `SLAB_FRONT` as hero; better than wrong circle.

## Migration Plan

Ship via PR → merge → Helm deploy. Optional re-upload of failed Guam item after deploy. Rollback = revert PR.
