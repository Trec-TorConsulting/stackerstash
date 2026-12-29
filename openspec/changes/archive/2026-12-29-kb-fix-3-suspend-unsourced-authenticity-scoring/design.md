# Design: Suspend unsourced authenticity scoring

## Context

Frequencies live in `acoustic_ping_profiles.json`, `authentication.py`, `bullion_and_hallmarks.json` and `frontend/src/data/coinPingProfiles.ts`. `evaluator.py` compares reeds exactly and defaults to `PASSED` when no checks ran. `hydration.py` copies `ping_frequency_hz_target` onto items.

## Goals / Non-Goals

**Goals:**

- Remove false verdicts immediately while keeping the capture code for later.

**Non-Goals:**

- Measuring new frequencies or licensing a third-party table.

## Decisions

### 1. Gate on data

Add `measurement_source`, `measured_at` and `reed_source` to profiles and clear current values. A data gate re-enables scoring per profile without another release, unlike a global flag.

### 2. Older clients

Serve profiles with null frequencies and reed counts so installed mobile builds have nothing to score. The server verdict stays authoritative.

### 3. Inconclusive mapping

Add an `INCONCLUSIVE` log outcome and map it to `UNVERIFIED` on the item, which avoids a new item status.

### 4. Keep the microphone policy

Leave `Permissions-Policy` unchanged so re-enabling needs no infrastructure change.

## Risks / Trade-offs

- **Users miss the feature** → Show a short explanation in the Verification Lab.
- **Removing badges surprises users** → Record the reason on the log and show it in verification history.

## Migration Plan

1. Ship gated profiles and evaluator changes, then run the re-evaluation command in dry-run and apply modes.
2. Rollback restores prior verdicts from the preserved original evaluation.
