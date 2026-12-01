# Design: Registry Albums, Cross-Slab Scoring & Want-Lists

## Context

`CollectionItem` already stores normalized `title`, `category`, `year`, `mint_mark`, `denomination`, `grading_service`, `grade`, `cert_number`, `card_set`, `card_number`, and `taxonomy_path`. A logical `UserAlbumSet` maps `CollectionItem` rows to `RegistrySlot` definitions without moving items out of their physical `Container`s.

## Goals / Non-Goals

- **Goals:**
  - Decouple logical set membership from physical containers so a single coin in `Safe #1 -> Slab Box` can fulfill a `Morgan Dollar` registry slot.
  - Score slots uniformly across `PCGS`, `NGC`, `CACG`, `ANACS`, `PMG`, `PSA`, `BGS`, `CGC`, and `RAW` (e.g., base grade points + variety/CAC/FT/EPQ bonus + key-date weight).
  - Let users auto-populate `WantListItem` entries from all empty slots in any album with one click.
- **Non-Goals:**
  - Global public leaderboard / Hall of Fame competition across all SaaS users in P1 (can be layered onto `public-showcase` later).
  - Automated bidding on external auction houses.

## Decisions

- **Template & Slot Schema:** `RegistryTemplate(slug, name, category, description, is_official)` with `RegistrySlot(template, position, label, match_criteria_json, weight, is_key_date)`. `UserAlbumSet(vault, template_nullable, name, custom_slots_json)` with `AlbumSlotAssignment(album_set, slot, item_nullable, manual_override)`.
- **Unified Scoring Formula:** Normalize numeric grade (`1`–`70` for coins/notes, `1`–`10` scaled × 7 for cards) × `slot.weight`, adding small transparent bonuses for `CAC` (`+1.0`), `EPQ/PPQ` (`+1.0`), or `RAW` penalty (`0` bonus, clearly labeled `Raw Est.`).
- **Auto-Match & Manual Override:** On demand or when items are added, suggest candidate matches by `(year, mint_mark, denomination)` or `(card_set, card_number)` while respecting manual slot assignments.
- **Want-List Alerts:** Reuse existing eBay Browse API integration in a daily/6-hourly Celery task for active `WantListItem(vault, title_query, max_price, min_grade, grading_service, auto_alert)` rows, creating an in-app/email notification when a matching listing is <= `max_price`.

## Risks / Trade-offs

- **Template Maintenance:** Maintaining every world coin series manually is unbounded. Mitigated by seeding 6–8 high-demand flagship templates (`Dansco 7070`, `Morgan`, `Peace`, `Lincoln`, `ASE`, `US Type Notes`, `Pokémon Base`) and giving users a fast **Custom Set Builder** + CSV slot import.
