# knowledge-base-browser Specification

## Purpose

Lets collectors search and browse the knowledge base, including glossary terms and care guides.

## Requirements

### Requirement: Search
Signed-in users SHALL be able to search published issues, types, varieties, errors, glossary terms and guides by text and filter by category, issuer, year and metal. Results SHALL be paginated.

#### Scenario: Search by name
- **WHEN** a user searches "1937-D three legged"
- **THEN** the matching variety is listed

#### Scenario: No results
- **WHEN** nothing matches
- **THEN** an empty state offers to clear filters

### Requirement: Browse and detail
Users SHALL be able to browse from category to issuer, type and issue. A detail page SHALL show known facts, labeled estimates, related varieties and sets, and sources with review dates.

#### Scenario: Detail
- **WHEN** a user opens an issue
- **THEN** facts, related records and sources are shown and unknown facts are omitted or marked unknown

### Requirement: Links with the collection
An item linked to an issue SHALL link to its knowledge page, and a knowledge page SHALL show how many of that issue the active vault holds and offer to add it to a want list.

#### Scenario: From item
- **WHEN** a user follows the reference link on an item
- **THEN** the issue page opens

#### Scenario: Vault isolation
- **WHEN** another vault holds the same issue
- **THEN** it is not counted

### Requirement: Availability on both clients
Search, browse and detail SHALL be available on web and mobile, and SHALL work offline over installed content.

#### Scenario: Offline
- **WHEN** a user searches without connectivity
- **THEN** results come from installed content and are marked as offline

### Requirement: Glossary
The glossary SHALL cover abbreviations and terms for coins, bullion, paper money and cards, including every abbreviation shown in the interface, each with expansion, domain and plain definition.

#### Scenario: Interface abbreviation
- **WHEN** the abbreviations used in the interface are checked
- **THEN** each has a glossary entry

#### Scenario: Ambiguous term
- **WHEN** an abbreviation has meanings in two domains
- **THEN** both are returned with their domains

### Requirement: Care guides
The knowledge base SHALL include guides on handling, storage, cleaning risks and conservation for coins, bullion, paper money and cards, linked from relevant issues and items.

#### Scenario: Relevant guide
- **WHEN** a user views a copper coin
- **THEN** a guide covering copper storage is linked

#### Scenario: No harmful advice
- **WHEN** guides are reviewed
- **THEN** none instructs users to clean or alter collectibles in ways that damage them
