# Spec Delta

## ADDED Requirements

### Requirement: Full Dansco 7070, Whitman folders, and Key vs Common slot badges
The seeded album templates SHALL include a complete 76-slot `Dansco 7070 U.S. Type Set`, Whitman Lincoln Cent folders (`1909–1940`, `1941–1974`), and Morgan/Peace/Mercury/Walking Liberty/Jefferson sets with `slot_tier` (`KEY_DATE` | `SEMI_KEY` | `COMMON` | `VARIETY`) on every `RegistrySlot`, and both Web and Mobile album slot grids SHALL badge empty slots clearly as `Key Date`, `Semi-Key`, or `Common`.

#### Scenario: Dansco 7070 exposes all 76 core type slots
- **WHEN** a user selects the `Dansco 7070 U.S. Type Set` template on Web or Mobile
- **THEN** the album creates 76 canonical slots covering Half Cents through Modern Dollars with accurate `slot_tier` tags

#### Scenario: Mobile AlbumsScreen reaches full parity with Web
- **WHEN** a collector opens Albums on iOS or Android
- **THEN** they can browse and instantiate official templates, view the slot grid with Key Date vs. Common badges, auto-match vault items, run the What-If upgrade simulator, and push missing slots to their Want List
