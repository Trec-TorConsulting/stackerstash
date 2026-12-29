# Design: More varieties, overlays, grade guides and alterations

## Context

Twelve series have text plates. `filter_photograde_plates` and client alias matching send any "penny" to Lincoln. Snow codes normalize to the Sheldon form.

## Goals / Non-Goals

**Goals:**

- Broaden coverage without weakening the verification bar.

**Non-Goals:**

- Complete die studies for any series.

## Decisions

### 1. Overlay authoring

A small internal tool to click marker positions on a normalized reference image and export coordinates.

### 2. Photographs

Prefer project-owned photography because grade-specific images are rarely openly licensed.

### 3. World scope

Limit to the most collected varieties in the three named countries.

## Risks / Trade-offs

- **Too few photographs** → Ship guides with plates and add photographs as acquired.

## Migration Plan

1. Additive releases per series. Migrate stored Snow codes with a reversible mapping.
