# Proposal

## Why

Plain OCR (even with `zxing-cpp` 1D/2D slab and COA barcodes) still misses curved coin legends, worn dates, foreign scripts, bullion artwork, and trading card art—while escalating every miss straight to cloud Gemini (`PLATFORM_GEMINI_API_KEY`) burns users' monthly cloud allowances and API spend. Adding a local visual embedding narrowing tier (**Stage 2B**) in front of a server-side self-hosted Ollama VLM (**Stage 2C**) and demoting metered Platform Gemini (**Stage 2A**) to last-resort fallback gives non-BYOK collectors CoinSnap-level, zero-setup backend identification at near-zero cloud cost.

## What Changes

- **Stage 2B — Local Visual Embedding Narrowing (`VISUAL_EMBEDDING`):**
  - Introduce an optional CPU-friendly ONNX vision embedder (using the existing `onnxruntime` runtime, e.g., `SigLIP` or `DINOv2`) and a deployment-wide `VisualReferenceEmbedding` vector index (`pgvector` in Postgres; NumPy cosine fallback in local SQLite dev).
  - High-similarity, high-margin matches with grounded OCR/barcode instance fields short-circuit locally via the confidence gate (`0` VLM calls, `$0` cloud cost). Partial visual matches (design/series narrowed, date/mint mark/serial missing) inject top-K visual similarity hints into the **user** prompt without modifying the byte-stable static system instruction prefix.
  - Strictly tenant-safe: the shared visual index stores only normalized embedding vectors and canonical reference metadata (no vault IDs, no raw user photos, no cert/serial numbers, no PII).
- **Stage 2C — Platform Self-Hosted Ollama VLM (`PLATFORM_OLLAMA`):**
  - Add server-only configuration (`PLATFORM_OLLAMA_URL`, `PLATFORM_OLLAMA_VISION_MODEL` default `qwen2.5vl:7b`, `PLATFORM_OLLAMA_TIMEOUT_SECONDS`, `PLATFORM_OLLAMA_MIN_CONFIDENCE`, `PLATFORM_OLLAMA_COOLDOWN_SECONDS`), reusing the existing SSRF-validated, IP-pinned Ollama client and `OLLAMA_ALLOWED_HOSTS` allowlist (e.g., in-cluster `http://ollama.ollama.svc.cluster.local:11434` on HomeLab K3S).
  - Runs for non-BYOK vaults after deterministic tiers and Stage 2B narrowing, receiving 2B's top-K visual hints plus OCR/barcode metadata, and performs Stage B cert confirmation if a slab cert number is extracted.
  - Uses a Redis circuit-breaker cooldown (`60s` default) on connection/timeout/5xx errors and reserves remaining deadline budget for Stage 2A fallback when `PLATFORM_GEMINI_API_KEY` is configured. Low-confidence or empty-title outputs escalate to Stage 2A when available.
  - Does **not** consume the owner's monthly metered cloud vision allowance.
- **Stage 2A — Platform Gemini Demoted to Last Resort (`PLATFORM_GEMINI`):**
  - For non-BYOK vaults, `PLATFORM_GEMINI_API_KEY` is invoked **only** when deterministic tiers, Stage 2B (`VISUAL_EMBEDDING`), and Stage 2C (`PLATFORM_OLLAMA`) fail to produce a confident, grounded candidate (or when Stage 2C is unconfigured, in cooldown, timed out, or below confidence threshold).
  - Receives Stage 2B's top-K visual hints in the user prompt and remains the sole metered cloud identification path (Free 10, Plus 100, Unlimited 500, Dealer Pro 2000; HTTP 402 `PLATFORM_VISION_QUOTA` when exhausted).
- **BYOK Vaults & Graceful Degradation:**
  - Vaults with saved vision BYOK credentials continue to bypass both Stage 2C (`PLATFORM_OLLAMA`) and Stage 2A (`PLATFORM_GEMINI`), while still benefiting from Stage 2B's local visual narrowing hints.
  - Missing ONNX weights, an empty embedding index, unset `PLATFORM_OLLAMA_URL`, or unset `PLATFORM_GEMINI_API_KEY` degrade cleanly as no-ops without errors or fake matches.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `vision-identification`: Add Stage 2B local visual embedding narrowing/short-circuit (`VISUAL_EMBEDDING`), add Stage 2C server-side self-hosted Ollama VLM tier (`PLATFORM_OLLAMA`) with circuit-breaker cooldown and deadline budgeting, and demote Stage 2A (`PLATFORM_GEMINI`) to last-resort platform fallback.
- `tiered-access-and-billing`: Clarify that the monthly platform vision allowance applies exclusively to metered cloud `PLATFORM_GEMINI` calls; `VISUAL_EMBEDDING` and `PLATFORM_OLLAMA` resolutions do not consume allowance units.

## Impact

- **Backend:** `backend/apps/vision/` (new `embeddings.py`, `VisualReferenceEmbedding` model & migration, `services.py` cascade ordering and user-prompt hint injection, `build_visual_reference_index` management command), `backend/apps/accounts/platform_vision.py`, `backend/config/settings.py`.
- **Environment & Ops:** New optional env vars documented in `.env.example` and configured for production in the HomeLab K3S Helm chart (`~/Projects/Personal/HomeLab-Redo/stackerstash/values.yaml`).
- **Out of Scope:** Training custom fine-tuned vision models, storing raw user photos in the shared embedding index, modifying BYOK credential encryption, or requiring a GPU for local SQLite development.
