# Tasks

## 1. Workspace preference

- [x] 1.1 Add `Workspace.collection_completeness_report_enabled` BooleanField default `True` with migration; verify migrate on fresh and existing DB
- [x] 1.2 Expose the field on workspace list/create/settings GET/PATCH (owners only on PATCH); verify API tests for default true, owner false, viewer rejected
- [x] 1.3 Add Settings toggle on web and mobile next to Auto-Sort; verify owners can toggle and non-owners see disabled control

## 2. Static collection packs and global learning cache

- [x] 2.1 Define storage for collection/set definition packs (set key, slots, match criteria, coverage tier, provenance) and seed CORE packs for primary identify categories (major US coin date/mint series, flagship bullion series, Goldback/paper series stubs, card set checklists, Frack series); verify offline queries return slots and operator coverage lists the domain
- [x] 2.2 Implement deployment-wide learning cache with set-level and item→set keys; enforce writers strip workspace/user/item/photo/price/holdings; verify unit tests reject dirty payloads and cross-vault reads return facts only
- [x] 2.3 Implement dual-key lookup (fastest validating hit) and auto-promote to static packs after confidence + reuse thresholds; verify promote happens on threshold and low-confidence rows never promote
- [x] 2.4 Add tests that a second request for the same set/item identity never triggers a second AI learning call when cache is warm

## 3. Completeness engine and BYOK learning

- [x] 3.1 Implement completeness engine (started sets ≥1 owned) over static packs + learning cache for coins, slabs→identity, bullion series, paper/Goldback, cards, Frack; verify partial Lincoln/Morgan and card/Frack fixtures list expected gaps
- [x] 3.2 Apply shared condition/finish cues when majority-owned and definition supports them; verify BU vs mixed-condition fixtures
- [x] 3.3 On static/cache miss with vision BYOK, call BYOK AI once, write privacy-clean global learning, return gaps; without BYOK show unknown-gaps; verify both paths and cross-vault cache reuse
- [x] 3.4 Support retry of still-unknown sets after BYOK limits clear without re-calling cached sets; verify quota-skip then retry fixture
- [x] 3.5 Wire into `build_vault_reports` gated by workspace flag; verify enabled payload includes collections and disabled skips the engine
- [x] 3.6 Render Collection completeness on web `ReportsPage` with progress, missing labels, catalog-limited/unknown states; verify enabled/disabled/empty frontend tests; viewers read-only

## 4. Init ID cascade

- [x] 4.1 Insert global learnings + static collection pack lookup after OCR/barcode/hash and before text-LLM/Vision AI; verify OCR+cache hit returns zero Vision AI calls including for a non-BYOK workspace reading a community-learned row
- [x] 4.2 Verify Vision AI still runs only when non-AI tiers miss, preserving existing cascade tests

## 5. Non-AI vault uplift and spot/melt

- [x] 5.1 Implement closed-market nightly uplift rotator covering ~1/7 of active vaults per night with `last_uplifted_at` (or equivalent); verify a simulated week touches each vault once and the job never calls AI
- [x] 5.2 Uplift fills empty/`AUTO` identity/specs/set membership from static/learnings; normalize near-canonical USER titles; never overwrite USER-locked market price or certified grade; verify fixtures for fill, normalize, and lock preserve
- [x] 5.3 Flag photo/evidence and cost-basis gaps without inventing data; verify flags appear for missing reverse / missing purchase price
- [x] 5.4 Refresh stale melt and deterministic non-AI quotes during uplift; verify stale melt is recomputed and multimodal AI is not invoked
- [x] 5.5 Implement hourly spot refresh + melt recompute while market open; verify open-hours job updates melt and closed-hours skips that cadence

## 6. Integration check

- [x] 6.1 Run focused backend/frontend tests for settings, reports, learning cache, identify cascade, uplift, and spot/melt; fix regressions so the focused suite is green
