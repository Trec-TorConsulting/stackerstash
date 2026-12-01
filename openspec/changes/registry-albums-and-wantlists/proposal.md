# Proposal

## Why

Serious numismatists and card collectors are forced into walled gardens: PCGS Set Registry excludes NGC slabs, NGC/PMG split coins and paper currency into separate apps, and neither tracks raw Dansco/Whitman album coins or trading cards. Stackers Stash tracks physical containers (`Safe -> Tube`), but has no *logical set/series completion engine* mapping vault items against canonical album/registry checklists, no "What If?" upgrade simulator for coin shows, and no Want-List / Trade-List with target price alerts.

## What Changes

- Add a **Registry & Physical Album Completion Engine** with built-in canonical templates (`Dansco 7070 US Type Set`, `Morgan Dollars`, `Lincoln Cents`, `American Silver Eagles`, `US Small-Size Type Notes`, `Base Set Pokémon`) plus a **Custom Set Builder**.
- Render **Visual Album Grids** showing Owned slots (thumbnail, grade badge, slab/raw indicator) vs. Missing slots, Completion %, and Average Grade.
- Implement **Cross-Slab Unified Registry Scoring** combining PCGS, NGC, CACG, ANACS, PMG, PSA, BGS, CGC, and Raw coins/notes/cards in a single set score (breaking PCGS's single-slab lock-in).
- Add a **"What If?" Upgrade Simulator** where users test adding or upgrading a slot (e.g., scanning a coin at a show) to preview exact set score, average grade, and net cost delta before buying.
- Add a **Want-List & Trade-List** (auto-populatable from missing album slots!) with max target price, minimum grade filters, periodic eBay/auction target-price alerts, and shareable/exportable Trade-List.
- Gate full Registry/Album Engine & "What If?" Simulator on `Plus` (`$9.99/mo`) and higher tiers (Free gets 1 starter album + basic Want-List).

## Capabilities

### New Capabilities
- `registry-albums-and-wantlists`: Canonical and custom set/album templates, auto/manual slot matching, cross-slab unified scoring, visual missing-slot grids, "What If?" upgrade simulator, and Want-List/Trade-List with target-price alerts.

## Impact

- **Backend**: `RegistryTemplate`, `RegistrySlot`, `UserAlbumSet`, `AlbumSlotAssignment`, and `WantListItem` models; seed management command for canonical templates; `/api/v1/registry/` and `/api/v1/wantlist/` endpoints; Celery watcher checking eBay Browse active listings against `WantListItem` target prices.
- **Frontend (PWA)**: **Albums & Registry** page (visual binder/album grid, completion %, cross-slab score, "What If?" modal) and **Want-List & Trade-List** tab/page.
- **Billing**: Free (1 active album), `PLUS`+ (unlimited albums, "What If?" simulator, automated want-list alerts).
