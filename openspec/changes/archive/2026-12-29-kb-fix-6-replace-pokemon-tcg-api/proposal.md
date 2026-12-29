# Proposal: Replace the Pokémon TCG API

## Why

The pokemontcg.io API shuts down on March 1, 2027. Pokémon enrichment, pricing during appraisal and the weekly catalog sync all depend on it, and its data repository has no license for redistribution.

## What Changes

- Move Pokémon card lookup, pricing and catalog sync to TCGdex.
- Map legacy set and card identifiers to the new ones and keep existing records and items linked.
- **BREAKING** Retire the Pokémon TCG API key setting and delete stored keys.
- Replace pokemontcg.io links and documentation.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `trading-card-specs-and-catalog`: Use TCGdex for Pokémon data
- `multi-source-appraisal-engine`: Use TCGdex for Pokémon pricing
- `identity-tenancy`: Retire the Pokémon TCG credential

## Impact

- `valuation/providers.py`, `valuation/services.py`, `catalog/reference_sync.py`, `accounts/models.py` plus a migration.
- `frontend/src/components/valuation/CardSpecsCard.tsx`, `ByokCredentialsSection.tsx`, `mobile/src/screens/settings/SettingsScreen.tsx`, `docs/USER_GUIDE.md`.

## Dependencies

- Covers audit fix 6. Must be in production before March 1, 2027.
- Independent of the other fixes. `kb-content-trading-cards-core` builds on this provider.
