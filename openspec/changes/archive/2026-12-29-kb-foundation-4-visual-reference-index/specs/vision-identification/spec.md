# Spec Delta

## MODIFIED Requirements

### Requirement: Local visual embedding narrowing and short-circuit (Stage 2B)
The system SHALL support an optional CPU-based ONNX visual embedding tier querying a deployment-wide, tenant-safe reference index (`pgvector` on Postgres; NumPy cosine fallback on SQLite). High-similarity matches passing the confidence gate with grounded OCR/barcode fields SHALL resolve as `VISUAL_EMBEDDING` without calling a VLM or consuming allowance; partial matches SHALL inject top-K hints into the user prompt only. Missing weights or an empty index SHALL degrade as a no-op.

#### Scenario: High-similarity visual match with grounded OCR short-circuits locally
- **WHEN** Stage 2B finds a top-1 reference match meeting the category's calibrated similarity and margin thresholds (defaults `>= 0.90` and `>= 0.06`), and OCR/barcode supplies the required category instance fields so `evaluate_confidence_gate()` passes
- **THEN** identification returns `provider_used: "VISUAL_EMBEDDING"`, makes zero VLM calls, and does not decrement the owner's monthly platform vision allowance

#### Scenario: Visual narrowing hit enriches downstream VLM user prompt
- **WHEN** Stage 2B finds top-K reference matches with cosine similarity `>= 0.75` that do not pass the local short-circuit gate (e.g., missing date, mint mark, or serial number)
- **THEN** identification attaches up to 3 visual similarity candidates to the user prompt text (leaving the static `IDENTIFICATION_PROMPT` system prefix unchanged) and continues to Stage 2C, BYOK, or Stage 2A

#### Scenario: Missing ONNX model or empty index degrades cleanly
- **WHEN** `VISUAL_EMBEDDING_MODEL_PATH` is unset/missing or the `VisualReferenceEmbedding` table is empty
- **THEN** Stage 2B returns no match without raising an error, logs at debug level, and continues the identification cascade normally

#### Scenario: Shared visual index isolates tenant data
- **WHEN** embeddings are queried or indexed in `VisualReferenceEmbedding`
- **THEN** stored rows contain only normalized embedding vectors, `model_version`, `side`, and canonical reference metadata (`reference_key`, `category`, `series`, `title`) with no workspace IDs, user image blobs, or instance serial/cert numbers
