# Spec Delta

## ADDED Requirements

### Requirement: Live Web PWA offline reference cascade with valid categories and vault-cache isolation
`ScanAddPage` SHALL invoke `runLocalReferenceCascade()` against the SHA-256-synced IndexedDB corpus covering all normalized tables, SHALL emit only valid `CollectionItem.Category` values (never `"BULLION"`), SHALL integrate `BarcodeDetector` plus optional lazy-loaded WASM OCR, and SHALL keep non-PII public corpus storage separate from `purgeClientVaultCaches()`.

#### Scenario: Local cascade never emits invalid BULLION category
- **WHEN** `runLocalReferenceCascade()` matches a PAMP Suisse 100g bar or silver round offline
- **THEN** it returns `category: "BAR"` or `"ROUND"` (never `"BULLION"`) so saving passes API validation

#### Scenario: Logout purges vault caches without deleting public static corpus
- **WHEN** a user logs out or receives HTTP 401 on Web PWA
- **THEN** all user/vault/draft/POS IndexedDB stores are wiped immediately while the non-PII public static corpus remains cached
