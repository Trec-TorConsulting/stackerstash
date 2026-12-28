## ADDED Requirements

### Requirement: Scan Preview Enrichment and RAG Grounding
The vision identification pipeline SHALL lift survival, key-date tier, refiner, bar dimension, star-note rarity, and card fields into preview candidates and SHALL append concise local corpus RAG hints only to the user portion of the Vision AI prompt.

#### Scenario: Prompt prefix remains cache-safe
- **WHEN** Vision AI escalates with a local corpus match
- **THEN** the system instruction prefix `IDENTIFICATION_PROMPT` remains unchanged
- **AND** up to three local corpus grounding facts are appended to the user prompt text
