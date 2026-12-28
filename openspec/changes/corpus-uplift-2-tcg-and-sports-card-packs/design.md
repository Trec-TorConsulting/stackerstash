# Design

## Approach
Keep the compact tuple schema `[set_code, card_number, card_name, rarity]` so packs stay tiny, facts-only (no copyrighted artwork or static USD prices), and fast to index offline on Web IndexedDB and Mobile AsyncStorage. Merge existing curated `packs/cards/*.json` fixtures (such as the full 102-card Pokémon Base Set) with expanded flagship checklists and new NFL, MLB, and NBA sports packs. Expose all 6 packs identically via `/api/v1/catalog/reference/tcg-packs/`.
