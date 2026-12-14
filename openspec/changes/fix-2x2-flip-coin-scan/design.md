# Design

## Context

See proposal.md for why a 1979 cent in a 2x2 is framed, cropped, and identified wrong. The behaviors to meet are the added requirements under this change. The current code already intends a coin cutout for a flip (`catalog-inventory` scenario "Flip or 2x2 holder") and already remaps category `FLIPPER` to `COIN`. Those steps lose to three local rules:

- Native live detection collapses a square holder onto an inner disk only when the disk is at least 28 brightness steps darker than the cardboard and the holder was labeled a slab in a narrow aspect band. The PWA detector has no inner-disk step, so a filled square stays a slab or a card.
- Server auto-crop keeps a rectangle whenever a circle is under 25% of that rectangle. A 19 mm cent in a 2-inch flip is about 11%. Handwriting around the window also marks the circle as a coin embedded in a card, which skips the circular cutout.
- A small crop that is mostly white glare is discarded. The vision prompt still tells the model that any cardboard 2x2 is a flipper and to read handwritten `.999` weight off it. Category is forced back to `COIN`, but silver weight, fineness, and a wrong title are not.

Identify runs on the client preview. Vault storage runs server crop on the uncropped original. Both paths have to isolate the coin.

## Goals / Non-Goals

**Goals:**

- One rule on PWA and native: a round rim inside a near-square holder is the subject.
- The same rule on the server for automatic crop and clean cutout, without punching coins out of wide cards.
- A glare hotspot warns and still leaves a coin-centered image.
- Normalization that a circulating cent cannot keep bullion metal, and that 1979 plus a Lincoln or Memorial face is a Lincoln Memorial cent.
- A `2x2` note so existing auto-sort files the coin under `Coins / Flip-2x2`.

**Non-Goals:**

- New tables or a holder column.
- Changing assay-card, proof-set, graded-slab, or trading-card behavior.
- Guessing 1979-S proof types.
- The production media redirect work in `fix-production-edge-media-and-trust`.

## Decisions

### 1. Rim inside a near-square holder, not a dark blob

Live shape on both clients uses the coin rim when the outer component is near-square (filled corners, not a trading-card aspect) and a circle sits inside it. Brightness of the copper field is not the test. A fixed "28 steps darker than the cardboard" test fails on a Lincoln cent, which is close in tone to tan cardboard, and it fails when glare splits the dark pixels.

The PWA detector gains this step. The native detector replaces the dark-disk gate with the same rim test so the two clients do not drift.

Card-aspect outers stay cards, including a printed coin on a novelty card. That guard already exists and stays.

Alternative considered: run the server circle detector in the browser. Rejected for the live path because the viewfinder already has a luma buffer and only needs a rim check at analysis resolution. The server keeps its own circle detector for the stored photo.

### 2. Near-square holder loses to the circle; a wide card does not

On the server, automatic crop and clean cutout prefer the circle when it is centered in a near-square rectangle, even if the circle is well under a quarter of the rectangle. The existing "keep the holder" rule stays for wide rectangles (notes, slabs, assay cards).

The embedded-coin check treats a colorful annulus as an assay card. A tan flip with handwriting is not that. A near-square, low-saturation surround does not suppress the circular cutout. A wide, colorful card still does.

Shape hint for a detected flip coin is `coin` from capture through upload. The server already maps taxonomy `Flip-2x2` and category `FLIPPER` to `coin`; this change does not rely on category `FLIPPER` being set first.

Alternative considered: always crop to the largest circle in any photo. Rejected because it would pull a printed coin out of an assay card, which the current card rule is there to prevent.

### 3. Glare warns; it does not delete the coin

If a coin rim is found, a bright hotspot inside or beside it does not reject the crop. The existing quality warning still tells the user to tilt the flip. If no rim is found, keep the frame that was uploaded, say the coin was not isolated, and do not write an empty image.

Alternative considered: block save until the user retakes. Rejected because the shutter and the override path are already non-blocking, and a partial window is more useful than a failed upload.

### 4. Split the flip prompt, then normalize

The identification prompt keeps the bullion-flip rule only when the piece or the handwriting shows fineness or a bullion weight and there is no circulating denomination. A cent, nickel, dime, quarter, half, or dollar legend, or a Lincoln or Memorial design, is category `COIN` with that coin's date and denomination.

Normalization after the model, including a vision hit and not only OCR:

- Cent or Lincoln or Memorial, with or without a readable `ONE CENT`, clears gold and silver metal, fineness, and troy-ounce weight.
- Year 1979 plus a cent or Lincoln or Memorial face becomes series Lincoln Memorial Cent. Year 1979 alone does not become a Susan B. Anthony dollar. Anthony or dollar design cues are required for that dollar.
- An illegible mint mark stays blank. No Type 1 or Type 2 proof variety is filled in.
- `metal_type` stays `NONE` for a circulating cent. Composition text may say copper alloy from the static Lincoln Memorial cent record (1959–1982). Setting metal to `COPPER` would make the vault require a fine troy-ounce weight and price the cent as copper bullion.
- Gross grams and diameter come from that static record when the match is the memorial cent. 1982 stays unresolved between copper and zinc unless the match says which.
- Notes gain a line that the coin is housed in a 2x2. The title stays the coin.

The client preview sent to identify is the coin-centered crop from decision 1. The original file is still what upload sends with automatic crop enabled, and decision 2 crops that on the server.

### 5. Sort from the note, not from category FLIPPER

`_is_flip_2x2` already treats the text `2x2` as a flip even when category is `COIN`. The holder line in notes is the signal. No schema change. A cent with no 2x2 note keeps the country path.

## Risks / Trade-offs

- [A square slab or capsule with a round window could be cropped to the coin only] → The near-square circle preference applies to raw flip intake, not to graded-slab dual split. Slab uploads keep the existing holder-plus-coin path.
- [Handwriting that is very colorful could still look like an assay card] → The suppression exception is aspect and low saturation of the surround, not the presence of ink. A wide colorful card is unchanged.
- [Vision can still misread a worn date] → Normalization only forces Lincoln Memorial when a cent or Lincoln or Memorial cue is present with 1979. A bare wrong year is not rewritten.
- [Identify and vault crop can diverge if only one path is fixed] → Tasks cover the client preview and the server crop separately, with a cent-in-flip fixture for each.

## Migration Plan

No data migration. Ship behind the normal branch and pull request. Existing bad photos can be reprocessed with the current recrop command after the crop rule changes; that is optional and not required to deploy. Rollback is reverting the change. Cached identifications below the existing confidence gate are not reused; a wrong high-confidence cache entry for the same image hash would need a rescan after deploy, which is acceptable because the crop bytes change.

## Open Questions

None. Mint-mark and proof-type guesses are specified as out of scope when the mark is not legible.
