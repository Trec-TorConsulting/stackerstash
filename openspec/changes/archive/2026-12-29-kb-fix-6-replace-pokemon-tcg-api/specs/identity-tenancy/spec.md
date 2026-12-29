# Spec Delta

## ADDED Requirements

### Requirement: Retired Pokémon TCG credentials are removed
The system SHALL delete stored Pokémon TCG API keys, SHALL reject new ones, and SHALL hide the setting on web and mobile.

#### Scenario: Old client
- **WHEN** an older client submits a Pokémon TCG key
- **THEN** the request is rejected with a message that the provider is retired

## MODIFIED Requirements

### Requirement: Encrypted BYOK API key vault
The system SHALL allow each vault owner to store, update, and delete personal API credentials (Gemini, OpenAI, Anthropic Claude, Groq, OpenRouter, PCGS, Greysheet, Numista, NumisMedia, eBay, PriceCharting, PSA, TCGplayer, Collectr, Ollama URL/Model) encrypted at rest and never returned in plaintext after save, automatically falling back to the owner's default vault credential when a secondary vault has no per-vault override.

#### Scenario: Save and mask provider key
- **WHEN** a user saves a Gemini, OpenAI, Anthropic Claude, Groq, OpenRouter, or PCGS API key in settings for the active vault
- **THEN** the system encrypts the credential at rest for that vault and returns only a masked suffix with override provenance in subsequent settings responses

#### Scenario: Secondary vault inherits default vault key
- **WHEN** a user has a Gemini, OpenAI, Anthropic Claude, or PCGS key saved on their default vault and switches to a newly created secondary vault with no local key configured
- **THEN** Vision AI, appraisals, deferred AI enrichment, and Ollama auto-sort automatically use the default vault's decrypted credential and Settings displays the key as inherited from the default vault

#### Scenario: Per-vault override and safe override removal
- **WHEN** a user saves a different API key on a secondary vault and later deletes that key on the secondary vault
- **THEN** the secondary vault uses its override key while configured, and deleting the override removes only the secondary vault's record so the secondary vault reverts to inheriting the default vault's key without deleting it

#### Scenario: Clear provider key
- **WHEN** a user removes a stored provider credential from their default vault
- **THEN** the system deletes the encrypted secret from the default vault and stops using that provider for the default vault and any secondary vaults that do not define their own override
