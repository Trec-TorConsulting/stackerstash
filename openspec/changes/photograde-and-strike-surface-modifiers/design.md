# Design

## Context

`SHELDON_SCALE_MAP`, `COIN_STRIKE_DESIGNATIONS`, and `parse_details_grade()` already exist in `backend/apps/catalog/reference_data/grading.py`, and AI raw-grade estimation produces `estimated_grade`, `estimated_grade_range`, and `grading_upside_usd`. However, `CollectionItem` has no numeric grade column for sorting, no indexed columns for strike/color/Details/CAC/eye-appeal/slab-generation, and neither Web nor Mobile offers side-by-side Photograde wear comparisons or structured modifier chips.

## Goals / Non-Goals

**Goals:**
- Enable true numeric grade sorting (`MS-65` > `AU-58` > `VF-20` > `G-4`) and indexed SQL filtering by strike, color, Details/problem status, and CAC sticker.
- Provide legally clean side-by-side Photograde comparison (`AG-3` through `MS-63`) with high-point wear checklists and vector wear-progression plates.
- Enforce series-aware strike/color eligibility guardrails and Details valuation safety automatically.

**Non-Goals:**
- Bundling copyrighted PCGS Photograde or ANA grading photographs.
- Replacing human eye-appeal judgment or third-party certification.

## Decisions

### 1. Dedicated Indexed Grading & Surface Modifier Columns on `CollectionItem`
- `numeric_grade` (`DecimalField(max_digits=4, decimal_places=1)`, null=True) — unified numeric rank (`1.0`–`70.0` for coins/notes, `1.0`–`10.0` for cards; parsed deterministically from `grade`, else `photograde_user_grade`, else `estimated_grade`).
- `photograde_user_grade` (`CharField(32)`, default `""`) — collector's manual Photograde estimate, distinct from certified `grade` and AI `estimated_grade`.
- `strike_designation` (`CharField(12)`, choices: `NONE`, `FS`, `FB`, `FSB`, `FBL`, `FH`, `DMPL`, `DPL`, `PL`, `CAM`, `DCAM`, `UCAM`, default `NONE`).
- `color_designation` (`CharField(8)`, choices: `NONE`, `RD`, `RB`, `BN`, default `NONE`).
- `is_details_grade` (`BooleanField`, default `False`).
- `details_reason` (`CharField(24)`, choices: `NONE`, `CLEANED`, `SCRATCHED`, `ENVIRONMENTAL_DAMAGE`, `WHIZZED`, `TOOLED`, `BENT`, `HOLED`, `PLUGGED`, `QUESTIONABLE_COLOR`, `ALTERED_SURFACES`, `CORROSION`, `DAMAGED`, `GENUINE`, default `NONE`).
- `surface_problems` (`JSONField`, default `list`) — stores all simultaneous problem codes when a coin has more than one (e.g. `["CLEANED", "SCRATCHED"]`); `details_reason` always mirrors the primary/most severe problem for indexed filtering.
- `cac_sticker` (`CharField(8)`, choices: `NONE`, `GREEN`, `GOLD`, default `NONE`).
- `eye_appeal_tier` (`CharField(12)`, choices: `UNRATED`, `BELOW_AVG`, `AVERAGE`, `ABOVE_AVG`, `PREMIUM`, default `UNRATED`).
- `slab_generation` (`CharField(32)`, default `""`) — normalized key (e.g. `PCGS_RATTLER`, `PCGS_DOILY`, `PCGS_OGH`, `NGC_FATTY`, `ANACS_SOAPBOX`).

Composite B-tree indexes scoped by `workspace`:
- `(workspace, numeric_grade)`
- `(workspace, strike_designation)`
- `(workspace, color_designation)`
- `(workspace, is_details_grade, details_reason)`
- `(workspace, cac_sticker)`
- `(workspace, grade)`
- `(workspace, estimated_grade)`

### 2. Clean-Room Vector Wear-Progression Plates + Pluggable CC0 Museum Slot
- Author clean-room SVG wear-progression plates for major U.S. coin series (Lincoln Cent, Jefferson Nickel, Buffalo Nickel, Mercury Dime, Roosevelt Dime, Standing Liberty Quarter, Washington Quarter, Walking Liberty Half, Franklin Half, Kennedy Half, Morgan Dollar, Peace Dollar) across `AG-3`, `G-4`, `VG-8`, `F-12`, `VF-20`, `XF-40`, `AU-50`, and `MS-63`.
- Each plate highlights series-specific high-point wear zones (e.g., Liberty's headband & ear hair on Morgan Dollars, wheat stalks & cheek on Lincoln Cents, horizontal crossbands on Mercury Dimes, lower bell lines on Franklin Halves, Monticello steps on Jefferson Nickels) with ANA-aligned original wear checklist text.
- Define an optional manifest field `cc0_photo_url` + `license` + `attribution` per `(series, grade)` so verified CC0/public-domain museum photos (Smithsonian NNC / ANS) can plug into the exact same comparison slot without code changes.

### 3. Series-Eligibility Validation Matrix
Store a deterministic `DESIGNATION_ELIGIBILITY` map in the shared static corpus:
- `FS` (Full Steps): Jefferson Nickel only.
- `FB` / `FSB` (Full Bands / Full Split Bands): Mercury Dime, Roosevelt Dime only.
- `FBL` (Full Bell Lines): Franklin Half Dollar only.
- `FH` (Full Head): Standing Liberty Quarter only.
- `DMPL` / `DPL` / `PL`: Morgan Dollar, Peace Dollar, eligible U.S. silver/gold classics.
- `RD` / `RB` / `BN`: Copper/bronze coinage (Half Cents, Large Cents, Flying Eagle, Indian Head, Lincoln Cents, Two Cents).
- `CAM` / `DCAM` / `UCAM`: Proof strikes (`PF`/`PR`).
Backend returns HTTP 400 on incompatible designations when `series` is known (with clear allowed list); UI chips filter dynamically to eligible designations only.

### 4. Valuation Suppression for Details / Problem Coins
- Whenever `is_details_grade = True` or `surface_problems` is non-empty, valuation logic sets a problem-coin flag and blocks straight-grade MS/PF price-guide premiums (re-using `parse_details_grade()` logic plus the structured column).

## Risks / Trade-offs

- **Vector plates vs. real photos:** Vector wear diagrams are less photorealistic than PCGS Photograde, so we pair them with precise high-point checklists and a pluggable CC0 museum-photo slot.
- **Ambiguous string grades during backfill (e.g. `"MS64+"`, `"Choice BU"`, `"UNC Details"`):** Backfill parser maps known plus/star/adjectival grades deterministically (`MS64+` -> `64.0`, `UNC Details - Cleaned` -> `numeric_grade=None`, `is_details_grade=True`, `details_reason=CLEANED`, `surface_problems=["CLEANED"]`) and never alters the original `grade` text.
