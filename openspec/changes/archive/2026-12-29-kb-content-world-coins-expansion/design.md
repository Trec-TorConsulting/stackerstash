# Design: World mints, ancient types, euro issues and other eras

## Context

`ancient.py` holds 17 rulers and maps every ANTONINVS to Antoninus Pius. `vision/cache.py` keeps responses for 30 days, longer than some provider terms allow.

## Goals / Non-Goals

**Goals:**

- Use open data at scale while containing license obligations.

**Non-Goals:**

- Attributing individual ancient dies or importing images without rights.

## Decisions

### 1. ODbL isolation

Keep imported datasets in their own tables and packs, linked by identifier only.

### 2. Server-first

Large ancient data is served online and offered as an optional pack.

### 3. Euro data

Use European Central Bank listings with attribution.

### 4. Other eras

Bound each by a checklist of frequently traded types from public-domain or licensed sources.

## Risks / Trade-offs

- **Share-alike reaching proprietary data** → Legal review of the isolation design before release.
- **Dataset size** → Measure sync and search cost during import.

## Migration Plan

1. Import into staging, validate counts against the publisher, then release per dataset.
