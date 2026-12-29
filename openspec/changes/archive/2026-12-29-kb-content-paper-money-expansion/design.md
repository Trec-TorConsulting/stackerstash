# Design: Banknote security, grading, US types and world notes

## Context

`us_friedberg_core.json` has six large-size rows. The `CHARTER` record kind is empty. `parse_numeric_grade` misreads adjectival banknote grades.

## Goals / Non-Goals

**Goals:**

- Broad US type coverage and deep coverage for a defined set of countries.

**Non-Goals:**

- Every world note ever printed. Computing savings bond redemption values.

## Decisions

### 1. World scope

Start with the euro area, United Kingdom, Canada, Mexico, Australia, Switzerland, Japan and China for series from about 1960.

### 2. Catalog numbers

Identify notes descriptively and include Friedberg or Pick numbers only where rights review allows.

### 3. Charters

Use National Archives and Comptroller of the Currency records.

## Risks / Trade-offs

- **Central banks omit serial rules** → Leave them empty.

## Migration Plan

1. Release per area, reparsing stored banknote grades with a reversible migration.
