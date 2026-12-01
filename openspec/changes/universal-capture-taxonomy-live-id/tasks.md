# Tasks

## 1. Taxonomy data model and API

- [x] 1.1 Add `TaxonomyNode` model (parent, slug, name, kind) and `CollectionItem.taxonomy_node` + cached path fields with migration; verify `manage.py migrate` succeeds on a clean DB
- [x] 1.2 Seed Main roots and first-level branches (Goldback, Silverback, World, Flip-2x2, Frack, Trading + major sports/franchises, premium mints Geiger/Valcambi/etc.); verify seed command is idempotent and node counts match expectations
- [x] 1.3 Implement taxonomy tree list + item filter-by-path-prefix API; verify API tests cover prefix filter and tree listing
- [x] 1.4 Backfill paths from `sort_category`/`sort_subcategory` with dual-write of legacy fields; verify migration tests for sample Coins/US, Bars/Geiger, Cards mappings

## 2. Auto-sort path assignment

- [x] 2.1 Extend `auto_sort.py` to assign full taxonomy paths for Goldback, Silverback, Flip-2x2, Frack, World/country, Trading sport/team/year, and premium mints; verify unit tests for each branch
- [x] 2.2 Implement grounded grow-on-ID node creation; verify nodes are created only with grounded evidence and skipped when ungrounded
- [x] 2.3 Respect taxonomy path override like existing sort override; verify override is not overwritten by background sort

## 3. Cutout parity matrix

- [x] 3.1 Add/extend fixtures and tests for raw coin/round circular CoinSnap cutouts (full rim, no desk); verify pytest passes
- [x] 3.2 Harden note/Goldback/Silverback deskew cutouts; verify transparent margin and no mat leak tests
- [x] 3.3 Harden trading card + Frack rect cutouts (outer face); verify inner-panel rejection tests still pass and Frack fixture keeps metal window
- [x] 3.4 Flip/2x2 cutout behavior with shape/taxonomy hint; verify coin-primary isolation test
- [x] 3.5 Bar/ingot cutouts preserve premium brand marks (Geiger/Valcambi-style fixtures); verify stamps remain in opaque subject bbox
- [x] 3.6 Graded card slab full-holder cutout (no circular dual-split); verify label set does not create SLAB_FRONT coin-split for card graders
- [x] 3.7 Regression: graded coin slab dual extract still returns coin + holder; verify existing four-image tests pass

## 4. Soft-assist (Native + PWA)

- [x] 4.1 Share readiness gate module (subject/center/sharp/lit → ready) used by native and PWA; verify unit tests for ready/not-ready cases
- [x] 4.2 Native viewfinder: green reticle + haptic on rising edge of ready without requiring Guided; verify screen tests / manual checklist notes
- [x] 4.3 PWA viewfinder: same green/haptic contracts via still-frame sampling; verify PWA tests or documented cadence difference only
- [x] 4.4 Ensure manual shutter never blocked by soft-assist state; verify shutter interaction tests

## 5. On-green identify and best-of-both prefill

- [x] 5.1 On steady green, capture downscaled still and call `/vision/identify`; show candidate chip; verify identify is not required for shutter
- [x] 5.2 Extend identify response with suggested `taxonomy_path` and field confidences; verify API schema/tests
- [x] 5.3 Implement best-of-both merge for Front+Back identify payloads with conflict list; verify merge unit tests (cert from label face, design from other, year conflict)
- [x] 5.4 Prefill intake from merge without auto-creating items; verify IntakeReview (native + PWA) saves only on user confirm
- [x] 5.5 Wire taxonomy path suggestion into intake editable fields; verify path appears and is user-overridable

## 6. Browse / intake UX and docs

- [x] 6.1 Collection grouped browse navigates taxonomy path depth; verify UI test or Story/fixture walkthrough
- [x] 6.2 Update user-facing docs for hierarchy, Frack/Silverback/Flip, soft-assist, and on-green ID; verify docs mention deferred Guided autosnap

## 7. Integration and ship

- [x] 7.1 Run focused backend pytest suites for taxonomy, auto_sort, image_processing, vision identify merge; verify green
- [x] 7.2 Run native/PWA scan-related tests; verify green
- [ ] 7.3 Open PR via branch → push → PR → merge workflow; deploy backend when ready; verify prod image tag and smoke soft-assist + one cutout type

## Workflow follow-up

- Archive this change after implementation review (`/opsx-archive` or bulk archive when complete).
- Follow-up change: Guided / Auto-Snap perfection and optional auto-create item on high-confidence ID.
