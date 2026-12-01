# Design

## Context

See proposal.md — Why. Production job `000e1970-…` used `OCR_TEXT`; follow-up `97a36cfc-…` was `CACHE` of that. Cascade step 3 in `identify_images` accepts any titled OCR_TEXT result when `len(ocr_text) >= 25` and `has_usable_hints`, then stores image cache—skipping Vision entirely. Appraisal then valued the hallucinated silver medal.

## Goals / Non-Goals

**Goals:**
- Stop motto-only OCR from finalizing bullion/medal IDs for circulating coins.
- Keep beneficial OCR_TEXT short-circuits for slabs/cards/notes with rich grounded text.
- Avoid poisoning the image cache with bad OCR_TEXT hits.

**Non-Goals:**
- Redesigning the full provider cascade order or removing OCR_TEXT entirely.
- Fixing Guided camera timers (separate change).
- Auto-correcting already-saved vault items (manual edit / rescan).

## Decisions

### 1. Gate OCR_TEXT accept with an explicit grounding function
- **Decision**: Add `_ocr_text_candidate_is_grounded(ocr_text, hints, candidate) -> bool` used before return + before `store_image_cache(..., "OCR_TEXT", ...)`.
- **Grounding rules (initial)**:
  - **Reject** if candidate claims `SILVER`/`GOLD`/`PLATINUM` (or purity ≥ ~0.9 with fine troy oz / multi-ounce weight) unless OCR/hints contain supporting metal/bullion tokens (`SILVER`, `GOLD`, `.999`, `oz`, `MEDAL`, refiner marks, etc.).
  - **Reject** medal/liberty-high-relief style titles when OCR lacks medal/bullion cues but matches circulating motto + year patterns.
  - **Require** for coin category: denomination present in OCR **or** static catalog match **or** strong type word (`CENT`, `DIME`, `NICKEL`, `QUARTER`, `DOLLAR`, `PFENNIG`, …) aligning with candidate.
  - **Allow** slabs when grading_service + cert_number appear in OCR/hints and candidate preserves them.
  - **Allow** cards when set/card_number/game cues appear in OCR and candidate category is `CARD`.
- **Alternatives**: Always run Vision (higher token cost); drop OCR_TEXT (loses cheap slab structuring). Gate is the balance.

### 2. On failed grounding → continue cascade (Vision), do not cache
- **Decision**: If OCR_TEXT returns but fails grounding, treat as non-final (log + append provider note) and proceed to compact Vision composite path. Never `store_image_cache` for that failed candidate.
- **Rationale**: Matches observed penny failure; Vision would see Lincoln + ONE CENT.

### 3. Strengthen pre-LLM local path for cent cues when present
- **Decision**: When OCR contains `ONE CENT` / `\bCENT\b` with a year, bias `parse_ocr_numismatic_hints` / static match toward US cent before text-only LLM when possible.
- **Rationale**: Defense in depth if reverse OCR is weak on a future shot; primary fix remains grounding + Vision escalate.

### 4. Cache hygiene
- **Decision**: Optionally delete/ignore existing CACHE entries whose `provider_used`/`cached_from` is `OCR_TEXT` and candidate fails grounding when looked up—or document one-off invalidation for the penny hash in tasks. Prefer check-on-read for OCR_TEXT-sourced cache hits so poisoned entries self-heal without a migration.

## Risks / Trade-offs

- [More Vision calls / tokens] → Mitigation: only escalate when grounding fails; slabs/cards with rich OCR still short-circuit.
- [False reject of real silver medals with sparse OCR] → Mitigation: escalate to Vision (correct path) rather than accepting empty form.
- [has_usable_hints too loose today] → Grounding on **candidate vs OCR** is the hard gate; optionally tighten hints separately.

## Migration Plan

1. Implement grounding + tests → PR → merge → deploy backend to K3s.
2. Rescan or edit the mis-ID’d 2019 cent item; CACHE check-on-read prevents repeat poison for that image hash after code ships.

## Open Questions

- None blocking: exact token lists for metal/bullion cues can be refined in implementation tests without changing the grounding requirement.
