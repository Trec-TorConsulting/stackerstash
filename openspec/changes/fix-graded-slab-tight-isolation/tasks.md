# Tasks

## 1. Isolation and acceptance

- [x] 1.1 Add carbon/dark-mat holder bounds detection for `shape_hint=slab` and wire it into `_isolate_rectangular_holder`; verify a synthetic small PCGS slab on a carbon-fiber mat yields a tight transparent-margin cutout with holder aspect
- [x] 1.2 Add `_is_tight_slab_cutout` (or equivalent) and use it to reject full-frame opaque faux slabs in dual extract keep/recovery; verify full-frame phone-portrait PNG is rejected
- [x] 1.3 When a tight holder is kept but coin-window isolation fails or is garbage, return holder-only (no circular face); verify with a unit test

## 2. Upload recovery

- [x] 2.1 Gate graded dual-split rectangular recovery on the tight-slab acceptance helper and drop engulfing/garbage coin faces; verify API test: small slab on carbon mat yields `SLAB_FRONT` with transparent desk and no bad circular-only vault hero
- [x] 2.2 Confirm existing happy-path dual-split and PMG skip tests still pass

## 3. Integration

- [x] 3.1 Run focused pytest for new isolation/recovery cases plus existing dual-extract tests and verify all pass
