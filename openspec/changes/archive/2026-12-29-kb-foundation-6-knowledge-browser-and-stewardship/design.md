# Design: Knowledge browser, corrections and upkeep

## Context

`/lookup` and `/glossary` serve single lookups. `maybe_promote` in `collection_learning.py` writes learned packs directly. `AdminPortalPage.tsx` and `MoreHubScreen.tsx` are the natural homes for operator and mobile entry points.

## Goals / Non-Goals

**Goals:**

- Close the loop from user report to released fix without bypassing version control.

**Non-Goals:**

- Public unauthenticated browsing and community editing.

## Decisions

### 1. Reuse retrieval indexes

Search uses the same indexes as candidate retrieval.

### 2. Export as patch

Operators export a patch for a pull request. Writing to git from production would need repository credentials on the server.

### 3. Suppression list

A small server-side table covers urgent cases between releases.

### 4. Original wording

Glossary and guides are written in-house from cited conservation guidance.

## Risks / Trade-offs

- **Report spam** → Rate limits and merging duplicates.
- **Feed drift** → Schema checks and alerts per feed.

## Migration Plan

1. Ship read-only browsing first, then reports and review, then feeds. Each is behind its own route and can be disabled.
