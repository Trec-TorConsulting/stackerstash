# Proposal

## Why

Vault photos and intake still lag CoinSnap-quality isolation across many collectible types, while sort is only a shallow `sort_category` / `sort_subcategory` pair that cannot express Paper/Goldback, Coin/World/country, Card/Frack, Card/Trading/sport/team/year, or premium bullion brands. Capture already has Guided green/autosnap concepts, but manual shutter needs a reliable soft-assist (green + haptic) and on-green piece identification that prefills intake—Native and PWA in sync—before Guided/Auto-Snap is perfected.

## What Changes

- Introduce a hierarchical collectible taxonomy (`Main / Sub / deeper…`) with full-depth structure for Paper (Goldback, Silverback, World/country), Coin (Flip·2x2, World/country), Card (Frack; Trading/sport/team/year…), and Bars/Rounds (premium mints such as Geiger, Valcambi), including seed + grow-on-ID nodes and migration from existing sort fields (**BREAKING** for clients that assume a single flat subcategory string as the only browse key).
- Require CoinSnap-quality cutouts for all covered types: raw coin/round, graded coin slab (coin + holder), Goldback/Silverback/note, trading card, Frack card, Flip/2x2, bar/ingot, graded card slab—preserving readable brand marks on premium bullion.
- Add soft-assist on the viewfinder (green reticle + haptic when subject/framing/sharpness/lighting are good) with **manual shutter only**; Guided/Auto-Snap perfection deferred.
- Trigger piece-level Vision identify on green/steady; merge Obverse+Reverse with best-of-both confidence; **prefill intake** (no auto-create item yet).
- Keep Native and PWA behavior parity except where PWA camera APIs force different sampling mechanics.

## Capabilities

### New Capabilities
- `collectible-taxonomy`: Canonical hierarchical taxonomy tree, path assignment on items, seed/grow rules, API browse/filter by path, and migration from `sort_category` / `sort_subcategory`.

### Modified Capabilities
- `catalog-inventory`: Grouped browse/filter by taxonomy path; cutout parity requirements for every covered type including Frack, Flip, Silverback, and premium bars/rounds.
- `auto-sort-classification`: Assign full taxonomy paths (not only primary + one subcategory); premium mint/refiner and World/country/card hierarchy rules.
- `guided-camera-capture`: Soft-assist green+haptic without requiring Guided mode; on-green ID trigger; explicit non-goal for Guided/Auto-Snap lock perfection in this change.
- `vision-identification`: On-green identify; best-of-both face merge; taxonomy path + field prefill into intake; no auto-create.
- `native-mobile-client`: Soft assist + on-green ID + haptic on Expo camera; shared contracts with PWA.
- `trading-card-specs-and-catalog`: Frack vs trading hierarchy and metal-bearing card attributes as needed for path leaves.
- `banknote-specs-and-catalog`: Goldback / Silverback as Paper subs and note-style capture/cutout expectations.

## Impact

- Backend: taxonomy models/API, migrations from `sort_*`, `auto_sort.py`, `image_processing.py` cutout matrix, `/vision/identify` response fields for taxonomy path + merge metadata.
- Native: `GuidedScanScreen` / camera metrics soft-assist without Guided, on-green identify stills, intake prefill merge UX.
- PWA: equivalent soft-assist + on-green ID with still-frame sampling where continuous analysis is limited.
- Clients that filter solely by `sort_subcategory` must adopt taxonomy path APIs; dual-write or compatibility aliases during migration.
