# Proposal: Precision Cutouts Across All Collectible Types & 100% Mobile Feature Parity

## Why
Stacker Stash catalogs a broad spectrum of collectibles: raw coins, graded slabs (PCGS/NGC/PMG), paper currency/Goldbacks, bullion bars, and trading cards. Benchmarked against specialized apps like CoinSnap, images must look pristine: no tabletop clutter, centered framing, tight subject fill, and clean transparent or adaptive backgrounds across both web and native mobile apps. 

Furthermore, as a core requirement, **the native iOS and Android apps must provide 100% feature parity with the Web/PWA experience**, including CSV collection importing, complete vault and member collaboration management, advanced multi-facet filtering, and BYOK/settings configuration.

## What Changes
1. **Adaptive Transparent Precision Cutouts Across All Collectible Types**:
   - **Circular Coins & Rounds**: Centered 1:1 square framing, ~96–98% subject fill, anti-aliased radial alpha mask with 100% transparent background.
   - **Graded Slabs (PCGS, NGC, PMG, ANACS)**: Dual-layer extraction — clean tabletop-clipped rectangular slab photo, plus automatic centered circular cutout of the inner coin/medal for hero presentation and list thumbnails.
   - **Paper Currency & Banknotes**: Automatic 4-corner contour detection with perspective deskewing (homography unwarping) to create a perfectly flat, rectangular note with transparent margins.
   - **Bullion Bars & Trading Cards**: Clean rounded-rectangle border detection and extraction with alpha transparency.
2. **100% Mobile App Feature Parity**:
   - **CSV Import on Mobile**: Native document picker allowing users to import collection CSVs (including CoinSnap exports) directly inside the iOS/Android app with validation and progress tracking.
   - **Vault & Collaboration Management**: In-app vault creation, switching, member invitations, and role management (Owner, Admin, Member, Viewer).
   - **Advanced Search & Filtering**: Multi-criteria filters matching web (category, metal type, grading service, year range, containers, tags, valuation range).
   - **Settings & BYOK**: Full user profile settings and custom LLM API key configuration (OpenAI, Anthropic, Gemini) directly within the native app.

## Capabilities

### New Capabilities
- `collection-csv-mobile-importer`: In-app mobile CSV parsing, field mapping, and batch ingestion matching the PWA importer.

### Modified Capabilities
- `catalog-inventory`: Extended `process_item_image` to support dual-mode slab extraction, perspective unwarping for paper notes, and rounded-rectangle bar/card extraction.
- `guided-camera-capture`: Upgraded edge detection heuristics to support automated 4-corner perspective detection and slab inner-coin focal centering.
- `native-mobile-client`: Added CSV import screen, full vault management, collaborator role administration, advanced filter modal, and BYOK settings.

## Impact
- All uploaded photos will be professionally presented without tabletop clutter.
- Slabs display both the verified holder and a high-resolution view of the enclosed coin.
- Zero feature gap between the Web/PWA and native iOS/Android mobile clients.
