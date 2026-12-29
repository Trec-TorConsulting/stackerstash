# Design: Populate the visual reference index

## Context

`VisualReferenceEmbedding` is empty unless `build_visual_reference_index --manifest` is run, and the stage is off without `VISUAL_EMBEDDING_MODEL_PATH`. The command can also embed images from certification lookups.

## Goals / Non-Goals

**Goals:**

- A repeatable path from licensed image to active index.

**Non-Goals:**

- Training a custom model. Trading card artwork, which lacks a redistribution license.

## Decisions

### 1. Sources

Prefer CC0 museum collections such as the Smithsonian Open Access set and images the project photographs itself. Mint and currency imagery is used only after checking its terms.

### 2. Store images outside git

Keep the manifest in `data/corpus/visual/` and images and releases in object storage.

### 3. Several views per type

Include varied lighting and wear where available to narrow the gap to phone photos.

### 4. Disable `--include-public-certs`

Rights to those images are unclear.

## Risks / Trade-offs

- **Gaps for some types** → Record exceptions and fill them with original photography.
- **Domain gap between studio and phone photos** → Calibrate on real held-out photos.

## Migration Plan

1. Deploy the model, build and evaluate a release, enable in shadow mode, then per category. Rollback reactivates the prior release or unsets the model path.
