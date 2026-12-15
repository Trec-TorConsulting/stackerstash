# Design

## Context

See proposal.md — Why. Observed production item `48585230-d40b-40e7-b35e-b06b9c239bd1` (2009-S Guam PCGS PR69): category/grading/cert correct, but only `OBVERSE`/`REVERSE` PNGs at 512×512 with circular alpha (corner α=0, √2 bbox-corner ratio). No `SLAB_FRONT`/`SLAB_BACK`.

Current dual path in `extract_coin_and_slab_images`:

1. Isolate rectangular holder → `slab_ok = clean_margin AND tall (≥1.15 aspect)`.
2. Try coin-from-holder when any of clean/tall/ok.
3. Else fall back to `detect_circular_coin` on the full frame and `extract_coin_cutout`.
4. Keep slab companion only when `slab_ok` (and coin found in holder, or tall-enough vs coin).

When `slab_ok` is false, step 3 can latch a large circle onto the holder body/label and return `(coin, None)`. Upload then stores that circular porthole as the face with no companion. `_should_split_graded_slab_photos` was true for this item; the miss is inside extract/keep logic, not intake eligibility.

Existing happy-path synthetics (`_synthetic_slab_with_inner_coin_window`) already assert both layers; they do not cover failed-`slab_ok` + large-circle fallback.

## Goals / Non-Goals

**Goals:**

- Graded coin-slab dual extract never persists a circular cutout of the full holder.
- Prefer rectangular holder companion when a plausible holder silhouette exists.
- Safe fallback to rectangular `shape_hint=slab` processing when dual cannot isolate coin or holder cleanly.
- Regression tests that fail on the Guam-style porthole outcome.

**Non-Goals:**

- Recropping existing production photos.
- Changing primary-photo preference between coin and slab when both exist.
- Client live-reticle / auto-crop changes (server remains authoritative for vault trim).
- Mint-mark / DCAM string enrichment.

## Decisions

### 1. Guard circular results that engulf the holder

Add a post-check after circular cutout candidates (raw-frame and in-holder): if the chosen circle’s diameter is a large fraction of the isolated holder’s short side **and** the opaque region still contains substantial non-coin structure (holder corners / label band outside an inscribed coin rim), reject it as a coin face.

**Why:** The Guam reverse is exactly “large disk over coin + label.” Rejecting that class is cheaper and safer than only tweaking `slab_ok` thresholds.

**Alternatives:** Only loosen `slab_ok` — helps some cases but still leaves the raw circular fallback dangerous. Rejected as sole fix.

### 2. Keep rectangular holder when `slab_clean` or `slab_tall` (not only both)

Treat a plausible holder silhouette (`slab_clean` **or** `slab_tall`, with minimum area / aspect sanity) as keepable for `SLAB_*` even when the other flag fails. Still require stronger evidence before trusting an in-holder coin cutout.

**Why:** Production failure mode was coin-only because `keep_slab` required full `slab_ok`. Partial holder isolation is still better than a porthole.

**Alternatives:** Always run `process_item_image(..., shape_hint="slab")` as second pass — heavier; use as upload-path last resort (decision 3).

### 3. Upload-path last resort: rectangular slab processing

In `upload_photo`, when `_should_split_graded_slab_photos` is true and dual returns `(coin_like, None)` where coin fails the holder-porthole guard, **or** `(None, None)`, fall through to `process_item_image` with `shape_hint="slab"` (and existing server hint override) instead of saving the unsafe circle or 400ing when a rectangular crop succeeds.

**Why:** Dual extract stays the fast path; upload must not strand graded slabs on coin masking.

**Alternatives:** Hard-fail the upload — worse UX than a rectangular holder photo.

### 4. Regression fixtures

Add synthetic (and optional fixture-based) cases:

- Tall PCGS-like holder with label band + inner coin window (existing path — keep green).
- Same holder rotated so label is inverted relative to coin.
- Landscape framing with label beside coin (Guam reverse geometry).
- Assert: companion `SLAB_*` present OR sole stored face is rectangular (height/width and corner alpha not circular-mask of holder); face circle, if present, fits inside the window.

## Risks / Trade-offs

- [Risk] Looser keep-slab keeps desk noise as “holder” → Mitigation: retain clean-margin / area / aspect sanity; prefer last-resort `shape_hint=slab` crop over unclean full-frame alpha.
- [Risk] Rejecting large circles drops legitimate oversized capsule/coin snaps → Mitigation: guard only on graded dual-split path / when a rectangular holder candidate exists.
- [Risk] Fallback path doubles CPU on hard images → Mitigation: only when dual returns unsafe/empty; normal slabs stay one-pass.

## Migration Plan

1. Land fix behind normal PR → merge → Helm deploy to `stackerstash` (existing workflow).
2. No schema migration. Optional later: operator re-upload / `recrop_collection_photos` for known bad items (out of scope here).
3. Rollback: revert the PR; dual-split behavior returns to previous fallback (porthole risk returns).

## Open Questions

None deferred — primary vs slab hero remains as today’s upload code (prefer slab when companion exists); specs do not change that in this change.
