## ADDED Requirements

### Requirement: 2026 Semiquincentennial coin visual reference coverage
The curated visual reference library SHALL include public-domain / U.S. Mint visual reference entries for 2026 Semiquincentennial circulating issues (including the 2026 Emerging Liberty Dime and 2026 Semiquincentennial Half Dollar), and deployment/management commands SHALL support idempotent seeding of `VisualReferenceEmbedding` in production.

#### Scenario: Visual index includes 2026 Emerging Liberty Dime
- **WHEN** `build_visual_reference_index` runs against the curated manifest
- **THEN** `VisualReferenceEmbedding` contains active entries for the 2026 Emerging Liberty Dime so Stage 2B can emit visual hints or short-circuit matches
