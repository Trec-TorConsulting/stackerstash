# Spec Delta

## ADDED Requirements

### Requirement: Corpus facts in scan preview
Preview candidates resolved to a corpus issue SHALL include that issue's available facts. Candidate context sent to AI SHALL be placed only in the per-request portion of the prompt.

#### Scenario: Cache-safe prompt
- **WHEN** identification escalates with candidates
- **THEN** the static instruction prefix is unchanged and candidates are in the per-request content

## MODIFIED Requirements

### Requirement: Local OCR and text-only catalog fallback
The system SHALL run local in-process OCR when multimodal vision providers are unavailable or fail, extract structured numismatic/currency hints, and perform a text-only LLM parse or deterministic catalog/cert/melt lookup so readable items return populated metadata instead of an empty form. Text-only results SHALL remain consistent with OCR evidence: the system SHALL NOT invent precious-metal bullion or medal identities from motto-only OCR that equally fits circulating coinage.

#### Scenario: Extract slab or banknote text via local OCR and text-only lookup
- **WHEN** all multimodal vision providers fail or are unconfigured and the uploaded image contains readable slab, banknote, or coin text
- **THEN** the system extracts text locally via OCR, parses structured hints (year, denomination, grading service, cert number, serial number, metal/purity), structures them via text-only AI and enriches catalog facts via PCGS/Numista/catalog lookup, and returns a populated candidate labeled with the fallback provider

#### Scenario: Send OCR text without images to text-only fallback
- **WHEN** local OCR extracts text and a lightweight text-only AI provider (such as Gemini Flash-Lite text, Groq, OpenRouter, or Ollama) is available
- **THEN** the system sends only the extracted text prompt with no image payload to structure the candidate metadata

#### Scenario: Reject motto-only silver medal hallucination
- **WHEN** OCR text from a Lincoln cent (or similar circulating US coin) contains year and mottos such as `LIBERTY` / `E PLURIBUS UNUM` / `UNITED STATES` but denomination cues like `ONE CENT` are missing or ignored by the text-only model, which returns a silver medal/bullion title
- **THEN** the system discards or refuses to accept that candidate as final `OCR_TEXT`, does not cache it as an image identification hit, and continues the cascade (Vision AI when available, otherwise a low-confidence / manual-friendly candidate without fabricated fine troy ounces)

## REMOVED Requirements

### Requirement: Scan Preview Enrichment and RAG Grounding
**Reason**: Three hint lines are replaced by candidate retrieval.

**Migration**: See `corpus-grounded-identification` and "Corpus facts in scan preview".
