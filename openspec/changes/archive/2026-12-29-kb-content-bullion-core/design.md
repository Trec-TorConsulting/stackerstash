# Design: Sovereign bullion, physical properties and counterfeits

## Context

`world_bullion_years.json` is 1 oz only. `DENSITY_G_PER_CM3` and `SIGMA_CONDUCTIVITY_TABLE` are unused at runtime while `_infer_sg_target` has its own values.

## Goals / Non-Goals

**Goals:**

- One dependable basis for bullion identity and physical checks.

**Non-Goals:**

- Private bars and refiners (`kb-content-bullion-expansion`). Acoustic measurement.

## Decisions

### 1. Mint sources

Take specifications from issuing mints and central banks.

### 2. Alloy properties

Use published materials data and store ranges where alloys vary.

### 3. Era records

Model each specification era once and generate yearly issues from it.

## Risks / Trade-offs

- **Mints omit thickness or tolerance** → Leave empty and use the labeled general tolerance.

## Migration Plan

1. Load programs, switch consumers, then delete old tables.
