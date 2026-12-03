# Tasks

## 1. Registry templates & album models

- [x] 1.1 Add `RegistryTemplate`, `RegistrySlot`, `UserAlbumSet`, `AlbumSlotAssignment`, and `WantListItem` models with migrations
- [x] 1.2 Create idempotent seed command populating flagship templates (`Dansco 7070`, `Morgan Dollars`, `Lincoln Cents`, `ASE`, `US Type Notes`, `Pokémon Base Set`); verify unit tests

## 2. Scoring, matching, "What If?" & Want-List API

- [x] 2.1 Implement cross-slab unified scoring engine and auto-match service respecting manual slot assignments
- [x] 2.2 Implement `/api/v1/registry/templates`, `/api/v1/registry/sets/` CRUD, `POST /api/v1/registry/sets/{id}/what-if`, and Free-tier (1 album) quota enforcement
- [x] 2.3 Implement `/api/v1/wantlist/` CRUD, "Add Missing Slots" bulk action, Trade-List export, and Celery eBay Browse target-price watcher

## 3. Frontend Albums & Want-List UI

- [x] 3.1 Build **Albums & Registry** page with visual Owned/Missing slot grid, Completion %, Cross-Slab Score, Custom Set Builder, and "What If?" Simulator modal
- [x] 3.2 Build **Want-List & Trade-List** view with target price/grade filters and alert toggles
- [x] 3.3 Run backend pytest and frontend vitest/build checks
