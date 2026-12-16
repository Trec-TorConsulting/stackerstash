## ADDED Requirements

### Requirement: Expanded US and world CORE identify corpus
The system SHALL maintain date/mint (or year where mint-invariant) static rows for remaining US CORE series beyond the classic silver set—including Lincoln Memorial/Shield cents, Jefferson nickels, Indian Head cents, Barber denominations, major Seated types, Eisenhower/Susan B. Anthony/Sacagawea/Presidential dollars, State and America the Beautiful quarters, and American Gold Eagle years—and SHALL maintain world CORE packs for Maple Leaf, Libertad, Krugerrand, Britannia, and Philharmonic bullion years plus major Canadian, UK, and Mexican circulating identities.

#### Scenario: Memorial cent date/mint resolves offline
- **WHEN** OCR or hints identify a 1960-D Lincoln Memorial Cent
- **THEN** local static match returns series, composition era, and physical specs without Vision AI

#### Scenario: Maple Leaf year resolves offline
- **WHEN** extracted text identifies a Canadian Silver Maple Leaf by year
- **THEN** the catalog returns country, metal, weight, purity, and series from static packs with zero AI tokens

### Requirement: Flagship trading-card checklists in static corpus
The system SHALL upsert full card-number rows (not set-index stubs alone) for configured flagship sets from public catalog APIs during weekly/static sync, storing identity fields only and SHALL NOT store TCG price grids in static tables.

#### Scenario: Pokémon Base Set card resolves by number
- **WHEN** local matching sees set code/base1 and card number 4
- **THEN** StaticCardSpec supplies the card name offline without Vision AI
