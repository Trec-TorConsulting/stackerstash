## MODIFIED Requirements

### Requirement: Multimodal Vision AI identification with fallback
The system SHALL identify items using a local-first cascade—checking image hash caches, decoding barcodes/QR codes, running local OCR, and matching the static reference catalog before invoking a text-only LLM tier on rich OCR text or escalating to Vision AI when local and text tiers cannot **confidently and grounded** resolve the item. A text-only LLM result SHALL NOT finalize identification when its title, denomination, metal, purity, or weight claims are not supported by the OCR text or a static/catalog match.

#### Scenario: Identify a Geiger silver bar or paper bill via Vision AI
- **WHEN** a user submits a photo of a Geiger silver slab or US/foreign paper banknote that requires Vision AI escalation
- **THEN** the system returns structured JSON fields (category, metal/weight or denomination/series, refiner/issuer, confidence score, and any unverified condition estimate clearly separated from certified grades) pre-filled into the item form

#### Scenario: Cascade across Gemini models on HTTP 429 quota error
- **WHEN** the primary Gemini model returns HTTP 429 or a quota-exhausted error
- **THEN** the system automatically retries the request against the next configured Gemini model in the cascade before falling back to secondary providers

#### Scenario: Resolve item locally via barcode, OCR, and static catalog without AI
- **WHEN** submitted photo(s) contain readable slab text, Goldback markings, or bullion inscriptions that match the static reference catalog
- **THEN** the system returns structured candidate metadata in under one second using zero AI tokens and labels the provider as local/OCR

#### Scenario: Text-only LLM tier when OCR extracts text without a static match
- **WHEN** local OCR extracts substantial text from the image(s) that does not match a static catalog entry **and** the text contains grounded identifying fields for the claimed type (e.g. denomination and/or metal for coins, cert+service for slabs, set/card number for cards)
- **THEN** the system may send only the extracted OCR text (without images) to the configured LLM before considering Vision AI

#### Scenario: Under-specified OCR mottos escalate to Vision AI
- **WHEN** OCR yields generic circulating mottos and a year (e.g. `LIBERTY`, `UNITED STATES`, `E PLURIBUS UNUM`, `2019`) without a grounded denomination/metal match, and no static catalog hit exists
- **THEN** the system MUST NOT finalize an `OCR_TEXT` bullion/medal candidate; it escalates to compact Vision AI (Gemini → Groq → OpenRouter → Ollama) using the photo(s)

#### Scenario: Compact Vision AI escalation with fallback
- **WHEN** local, OCR, and text-only tiers cannot confidently identify the item
- **THEN** the system sends a compact composite image to Gemini Vision (falling back to Groq, OpenRouter, or Ollama) and returns structured JSON fields or a `MANUAL_FALLBACK` response if all providers fail

#### Scenario: Fallback to Ollama when Gemini fails
- **WHEN** Gemini returns a rate-limit or network error and the workspace has an Ollama URL configured
- **THEN** the system retries identification against the Ollama vision model and labels the provider used

#### Scenario: Graceful manual entry when no AI provider is configured
- **WHEN** neither Gemini nor Ollama is configured or both fail
- **THEN** the system preserves the uploaded photos and lets the user complete and save the item manually without data loss

### Requirement: Local OCR and text-only catalog fallback
The system SHALL run local in-process OCR when multimodal vision providers are unavailable or fail, extract structured numismatic/currency hints, and perform a text-only LLM parse or deterministic catalog/cert/melt lookup so readable items return populated metadata instead of an empty form. Text-only results SHALL remain consistent with OCR evidence: the system SHALL NOT invent precious-metal bullion or medal identities from motto-only OCR that equally fits circulating coinage.

#### Scenario: Extract slab or banknote text via local OCR and text-only lookup
- **WHEN** all multimodal vision providers fail or are unconfigured and the uploaded image contains readable slab, banknote, or coin text
- **THEN** the system extracts text locally via OCR, parses structured hints (year, denomination, grading service, cert number, serial number, metal/purity), enriches them via text-only AI or PCGS/Numista/catalog lookup, and returns a populated candidate labeled with the fallback provider

#### Scenario: Send OCR text without images to text-only fallback
- **WHEN** local OCR extracts text and a lightweight text-only AI provider (such as Gemini Flash-Lite text, Groq, OpenRouter, or Ollama) is available
- **THEN** the system sends only the extracted text prompt with no image payload to structure the candidate metadata

#### Scenario: Reject motto-only silver medal hallucination
- **WHEN** OCR text from a Lincoln cent (or similar circulating US coin) contains year and mottos such as `LIBERTY` / `E PLURIBUS UNUM` / `UNITED STATES` but denomination cues like `ONE CENT` are missing or ignored by the text-only model, which returns a silver medal/bullion title
- **THEN** the system discards or refuses to accept that candidate as final `OCR_TEXT`, does not cache it as an image identification hit, and continues the cascade (Vision AI when available, otherwise a low-confidence / manual-friendly candidate without fabricated fine troy ounces)

## ADDED Requirements

### Requirement: OCR_TEXT candidate grounding before accept and cache
Before returning `provider_used=OCR_TEXT` as a successful final identification—and before storing that candidate in the image identification cache—the system SHALL verify that critical claims are grounded in OCR text or deterministic catalog/cert data. Ungrounded candidates SHALL escalate to Vision AI when providers remain available within the identify deadline.

#### Scenario: Grounded slab OCR_TEXT may short-circuit
- **WHEN** OCR includes a grading service and cert number (or other strong slab identifiers) and the text-only candidate preserves those fields
- **THEN** the system may accept and cache the `OCR_TEXT` result without Vision escalation

#### Scenario: Grounded ONE CENT OCR prefers circulating cent identity
- **WHEN** OCR text includes `ONE CENT` or equivalent cent denomination cues with a readable year
- **THEN** the system MUST NOT accept a silver/gold medal or multi-ounce bullion `OCR_TEXT` title; it resolves toward a US cent / Lincoln cent candidate via catalog or Vision rather than a precious-metal medal

#### Scenario: Ungrounded OCR_TEXT is not cached
- **WHEN** a text-only LLM returns a titled candidate that fails grounding checks
- **THEN** the system does not write that candidate into `ImageIdentificationCache` for the uploaded image hash
