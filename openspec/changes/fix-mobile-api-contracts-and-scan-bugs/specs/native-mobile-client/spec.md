## ADDED Requirements

### Requirement: Canonical mobile API contracts for search, portfolio, BYOK, categories, and valuation
The mobile client SHALL send `q` (debounced with `AbortSignal`), canonical `CollectionItem.Category` and grading service enums, `market_value_unit` with single post-upload appraisal, backend-aligned `PortfolioScreen` spot/P&L/allocation fields, and properly cased BYOK provider keys.

#### Scenario: Search, category, and "NONE" slab badge contracts match backend
- **WHEN** a user searches in `VaultHomeScreen`, filters by Raw/Graded or category, or views an ungraded item
- **THEN** the client sends `?q=...` with `isError` retry handling, filters with `PAPER`/`BAR`/`ROUND`/`SLAB` and `item.is_graded`, and never renders a `"NONE"` slab badge

#### Scenario: Intake valuation, single appraisal, PortfolioScreen, and BYOK keys align
- **WHEN** a user saves a scanned item, views `PortfolioScreen`, or configures BYOK keys in `SettingsScreen`
- **THEN** `createItem` sends `market_value_unit` with `auto_appraise: false` (appraising once after upload), `PortfolioScreen` renders accurate spot/P&L/allocation, and `gemini` casing and all supported BYOK providers match the backend

### Requirement: Production-safe mobile camera capture, normalizeImage bounds, and temp-file cleanup
The mobile client SHALL never fall back to `'mock_photo_uri.jpg'`, never upscale `<1600px` images or exceed `1600px` longest edge in `normalizeImage` (failing closed on error), clean up temporary photo/CSV files via `tempFileRegistry`, and isolate workspace caches.

#### Scenario: Camera failure and normalizeImage handle errors safely without EXIF leaks
- **WHEN** `takePictureAsync` fails or `normalizeImage` processes a portrait or <1600px photo
- **THEN** no `'mock_photo_uri.jpg'` is injected, `<1600px` photos are not upscaled, portrait longest edge is capped at 1600px, and `manipulateAsync` errors fail closed without uploading raw EXIF GPS

#### Scenario: Temp media/CSV cleanup and workspace cache isolation
- **WHEN** a scan, rotation, CSV import, workspace switch, or logout completes
- **THEN** `tempFileRegistry` deletes ephemeral files from disk and `queryClient.clear()` purges prior workspace/account data
