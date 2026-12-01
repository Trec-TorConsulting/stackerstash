# Proposal

## Why

Native mobile card intake uploads with `shape_hint=rect` and clean cutout enabled. On Pokémon-style cards, `detect_card_rectangle` often locks onto the strong inner attack/text panel instead of the outer card border, producing landscape half-card cutouts (observed on production item **Inteleon Vmax Alternate Art** obverse: `551×352` text-box crop). Football-style cards without that inner panel (e.g. **1991 Score Gene Atkins**) still frame correctly, so the failure mode is systematic for TCG layouts.

## What Changes

- Harden server-side rectangular card/slab detection so `shape_hint=rect` prefers the **outer collectible boundary**, not high-contrast inner artwork or rules-text panels.
- Apply trading-card aspect priors (~2.5∶3.5 portrait) and stronger outer-area preference when ranking rectangle candidates.
- Reject small/landscape “inner panel” winners when a larger, more card-like candidate exists.
- Add regression fixtures covering a full portrait card with a strong inner text rectangle that previously beat the outer border.
- No API contract changes; upload clients keep sending `shape_hint=rect` / `remove_background=true`.

## Capabilities

### New Capabilities

- (none)

### Modified Capabilities

- `catalog-inventory`: Require clean rectangular cutouts for trading cards / `shape_hint=rect` to preserve the full outer card (or slab) face and forbid collapsing onto nested inner panels.

## Impact

- Backend: `backend/apps/catalog/image_processing.py` (`detect_card_rectangle`, `_best_card_rect_from_contours`, `process_item_image` for `rect`/`slab`).
- Tests: `backend/tests/test_image_processing.py` (+ synthetic card-with-inner-panel fixture).
- Deploy: HomeLab K3s backend image after merge (mobile clients unchanged; existing bad photos need rescan/re-upload).
- Related but separate: native guided framing improvements are tracked in `native-subject-aware-guided-autosnap`.
