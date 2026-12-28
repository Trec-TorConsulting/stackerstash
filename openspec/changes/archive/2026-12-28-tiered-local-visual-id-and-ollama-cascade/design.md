# Design

## Context

See `proposal.md` for motivation. The current identification cascade in `backend/apps/vision/services.py` runs:
1. Image hash/dHash cache (`CACHE`)
2. `zxing-cpp` 1D/2D barcodes + `RapidOCR` + Stage A `CERT_LOOKUP`
3. Static reference catalog (`LOCAL_CATALOG`) & `COLLECTION_LEARNING`
4. Text-only LLM tier (`OCR_TEXT`, BYOK keys only)
5. Direct escalation to `PLATFORM_GEMINI` (when no BYOK) or BYOK Vision cascade (`GEMINI → OPENAI → CLAUDE → GROQ → OPENROUTER → OLLAMA`)
6. Post-vision `OCR_CATALOG` / `MANUAL` fallback

All steps share a single monotonic `35.0s` request deadline to stay safely under Gunicorn's worker timeout. Production runs on HomeLab K3S (namespace `stackerstash`, Helm chart `~/Projects/Personal/HomeLab-Redo/stackerstash`, Postgres, Redis, and in-cluster Ollama at `http://ollama.ollama.svc.cluster.local:11434` already supported by `OLLAMA_ALLOWED_HOSTS`). Local dev runs SQLite with no GPU required. `onnxruntime` is already installed via `rapidocr-onnxruntime`.

## Goals / Non-Goals

**Goals:**
- Narrow collectible design/series locally on CPU (`Stage 2B`) using visual embeddings with zero PyTorch dependency and zero cloud spend.
- Complete detailed identification (year, mint mark, privy mark, serials, grade/condition) on self-hosted Ollama (`Stage 2C`) grounded by `2B` hints + OCR/barcodes before touching any cloud API.
- Keep metered Platform Gemini (`Stage 2A`) strictly as a reliable last-resort safety net within the `35.0s` deadline.
- Preserve byte-stable static system prompts (`prompt_prefix.py`), strict multi-tenant isolation, SSRF protections, and zero-error degradation when optional models or services are absent.

**Non-Goals:**
- Fine-tuning custom vision models or shipping a PyTorch runtime inside the Django container.
- Storing raw user photos, vault IDs, or instance cert/serial numbers inside the shared visual embedding index.
- Changing BYOK provider priority, credential encryption, or `PlatformVisionUsage` quota limits.
- Moving Stage 2B/2C execution into the client (remains 100% backend so users configure nothing).

## Cascade Architecture

```mermaid
flowchart TD
    A["Intake Images (1-4)"] --> B["Stage 1: CACHE (SHA-256 / dHash)"]
    B -->|miss| C["Stage 2: zxing-cpp Barcodes + RapidOCR + Stage A CERT_LOOKUP"]
    C -->|miss| D["Stage 2: LOCAL_CATALOG + COLLECTION_LEARNING"]
    D -->|miss / incomplete| E["Stage 2B: ONNX Visual Embedding Index"]
    E -->|"sim >= 0.90, margin >= 0.06 & gate pass"| E_OUT["Return VISUAL_EMBEDDING ($0)"]
    E -->|"sim >= 0.75 (top-3 hints) or miss"| F["Stage 3: OCR_TEXT (BYOK text-only)"]
    F -->|miss / ungrounded| G{"Vault has BYOK?"}
    G -->|yes| H["BYOK Vision Cascade (Gemini -> OpenAI -> Claude -> Groq -> OpenRouter -> Ollama)"]
    G -->|no| I["Stage 2C: Platform Ollama VLM (qwen2.5vl:7b, unmetered)"]
    I -->|"conf >= 0.70 & titled"| I_OUT["Stage B Cert Confirm -> Return PLATFORM_OLLAMA ($0)"]
    I -->|"unconfigured / cooldown / timeout / conf < 0.70"| J["Stage 2A: Platform Gemini VLM (metered last resort)"]
    J -->|ok| J_OUT["Stage B Cert Confirm -> Return PLATFORM_GEMINI (1 unit)"]
    H -->|fail| K["OCR_CATALOG / MANUAL"]
    J -->|"fail / unconfigured"| K
```

## Decisions

### 1. Stage 2B Embedder: Lazy ONNX Runtime Singleton (`backend/apps/vision/embeddings.py`)
- **Choice:** Use `onnxruntime` (already present via `rapidocr-onnxruntime`) running a compact vision encoder configured by `VISUAL_EMBEDDING_MODEL_PATH` (default empty = disabled), targeting `SigLIP-base-patch16-224` or `DINOv2-small` INT8/FP16 ONNX weights with L2-normalized output vectors.
- **Why over PyTorch / `transformers`:** Keeps container image slim and CPU inference fast (~50–150 ms/image). Reuses the same thread-safe lazy loader + `60s` retry backoff pattern as `_OCR_LOCK` in `ocr.py`.
- **Clean extraction boundary:** Expose `compute_image_embedding(img_bytes: bytes) -> list[float] | None` so inference can relocate cleanly into `services/cv-ocr/` if `vercel-step4-cv-ocr-microservice-uplift` is applied later.
- **Alternative considered:** Perceptual hashing only (already used in `CACHE`). Too brittle across angles, lighting, and wear; cannot generalize from a reference specimen to a user photo.

### 2. Dual-Backend Vector Storage (`VisualReferenceEmbedding`)
- **Schema (`backend/apps/vision/models.py`):**
  - `id` (UUID PK), `reference_key` (slug, indexed), `category`, `series`, `title`, `side` (`OBVERSE` | `REVERSE` | `COMPOSITE`), `model_version` (string, indexed), `embedding_dim` (int), `embedding_blob` (`BinaryField` holding packed `float32` L2-normalized bytes for universal SQLite/Postgres parity), `updated_at`.
  - When Postgres with `pgvector` is detected/enabled (`VISUAL_EMBEDDING_USE_PGVECTOR=true`), an optional `VectorField` + HNSW/IVFFlat index accelerates top-K queries inside Postgres; otherwise a process-cached NumPy matrix (`float32`, invalidated on `model_version` / row count / max `updated_at`) computes exact cosine similarity in sub-millisecond time for tens of thousands of reference vectors.
- **Tenant safety:** Zero foreign keys to `Workspace`, `User`, or `CollectionItem`; no raw user image bytes or cert/serial numbers.
- **Alternative considered:** Dedicated external vector DB (Qdrant/Milvus/Chroma). Unnecessary operational footprint for a collectible catalog that fits cleanly inside Postgres (`pgvector`) and an in-memory NumPy matrix.

### 3. Narrowing vs. Short-Circuit Thresholds
- **Short-circuit (`VISUAL_EMBEDDING`):** Requires `top1_sim >= 0.90`, `(top1_sim - top2_sim) >= 0.06`, AND `evaluate_confidence_gate()` pass using merged OCR/barcode fields (so a bare coin photo without a legible year/mint mark never falsely locks in the wrong date/variety).
- **Narrowing hints (`>= 0.75`):** Top-3 deduplicated references (by `reference_key`) are appended to the **user** prompt as:
  `Visual similarity hints (verify visually against photo): - <title> (series=<series>, score=<0.xx>)`
  Never touches the byte-stable system prefix in `prompt_prefix.py`, preserving Gemini/OpenAI/Anthropic prompt caching.
- **Alternative considered:** Always short-circuiting on top-1 visual match. Rejected because visually identical series share multiple dates, mint marks, and varieties (e.g., 1921 vs. 1893-S Morgan Dollar).

### 4. Stage 2C Platform Ollama (`_identify_with_platform_ollama`)
- **Configuration (`backend/config/settings.py`):**
  - `PLATFORM_OLLAMA_URL` (default `""` = disabled)
  - `PLATFORM_OLLAMA_VISION_MODEL` (default `"qwen2.5vl:7b"`)
  - `PLATFORM_OLLAMA_TIMEOUT_SECONDS` (default `18.0`)
  - `PLATFORM_OLLAMA_MIN_CONFIDENCE` (default `0.70`)
  - `PLATFORM_OLLAMA_COOLDOWN_SECONDS` (default `60`)
- **Client reuse:** Calls the existing `_call_ollama_vision()` / `_post_ollama_chat()` path (already SSRF-validated, DNS/IP-pinned, bounded response, NDJSON/thinking-field safe, no `"format": "json"` grammar lock) using `OLLAMA_ALLOWED_HOSTS` (already permits `ollama.ollama.svc.cluster.local`).
- **Deadline budgeting:**
  - When `PLATFORM_GEMINI_API_KEY` is configured: skip Stage 2C if `remaining < 10.0s`; cap Stage 2C HTTP timeout at `min(PLATFORM_OLLAMA_TIMEOUT_SECONDS, remaining - 8.0)` so Stage 2A always has `>= 8s` to rescue.
  - When `PLATFORM_GEMINI_API_KEY` is unset: cap Stage 2C at `min(PLATFORM_OLLAMA_TIMEOUT_SECONDS, max(5.0, remaining - 2.0))`.
- **Circuit-breaker cooldown:** Redis key `vision:platform_ollama:cooldown` (TTL = `PLATFORM_OLLAMA_COOLDOWN_SECONDS`) set on connection error, timeout, or HTTP 5xx so a busy/offline homelab GPU node fails over instantaneously to Stage 2A.
- **Quality gate:** Reject empty title or `ai_confidence < PLATFORM_OLLAMA_MIN_CONFIDENCE` when Stage 2A is configured, escalating to Stage 2A rather than accepting a weak local VLM guess.
- **Stage B confirmation:** Runs `_record_vision_success(..., deadline=deadline, stage_a_checked=stage_a_checked)` so extracted slab certs are verified against grading authorities identically to Gemini.

### 5. Stage 2A Metering Isolation
- `_identify_with_platform_gemini()` remains the **only** identification path calling `reserve_platform_vision_unit()` / `refund_platform_vision_unit()`.
- `VISUAL_EMBEDDING` and `PLATFORM_OLLAMA` never touch `PlatformVisionUsage`.
- `platform_vision_status_for_owner()` continues to report cloud Gemini allowance accurately when `PLATFORM_GEMINI_API_KEY` is configured.

### 6. Reference Corpus Indexing (`build_visual_reference_index`)
- Management command reads a manifest/directory of public-domain or licensed reference images (US Mint releases, Goldback notes, major bullion bars/rounds, canonical TCG sets) and populates `VisualReferenceEmbedding` idempotently by `(reference_key, side, model_version)`.
- Optional flag `--include-public-certs` may embed already-stored `PublicCertIdentity.official_images` URLs only when explicitly opted in and compliant with upstream terms.

## Risks / Trade-offs

- **ONNX model RAM & cold start on K3S workers** → Keep `VISUAL_EMBEDDING_MODEL_PATH` opt-in, lazy-load once per Gunicorn worker with quantized INT8/FP16 weights (~80–150 MB), and expose a single clean interface ready to move to a dedicated CV/OCR sidecar/Cloud Run service later.
- **Ollama GPU contention causing slow Stage 2C responses** → Strict timeout cap reserving `>= 8s` for Stage 2A, plus `60s` Redis circuit-breaker cooldown after timeout/5xx/connection failures.
- **Visually similar coins differing only by year/mint/privy mark** → Short-circuit requires both margin `>= 0.06` and `evaluate_confidence_gate()` pass with grounded OCR/barcode fields; otherwise Stage 2B acts purely as a narrowing hint for Stage 2C/2A.
- **SQLite vs. Postgres vector query parity** → Canonical storage in `embedding_blob` (`float32`) ensures identical cosine scores in local SQLite dev and production Postgres; `pgvector` is strictly an acceleration layer.
- **Weak/hallucinated local VLM JSON on tricky items** → `PLATFORM_OLLAMA_MIN_CONFIDENCE` (`0.70`) gate + non-empty title requirement escalates uncertain reads to Stage 2A Gemini.

## Migration Plan

1. Ship code & migration (`VisualReferenceEmbedding`) with all new env vars defaulting to disabled (`""`) — zero behavior change on rollout until opted in.
2. Populate reference embeddings via `python manage.py build_visual_reference_index` and mount/set `VISUAL_EMBEDDING_MODEL_PATH` in `~/Projects/Personal/HomeLab-Redo/stackerstash/values.yaml`.
3. Enable `PLATFORM_OLLAMA_URL` (pointing to in-cluster Ollama with `qwen2.5vl:7b` pulled) in the HomeLab Helm chart and monitor `IdentificationJob.provider_used` distribution (`VISUAL_EMBEDDING` vs `PLATFORM_OLLAMA` vs `PLATFORM_GEMINI`) and latency.
4. Rollback: clear `PLATFORM_OLLAMA_URL` and/or `VISUAL_EMBEDDING_MODEL_PATH` in Helm values to revert immediately to Stage 2A `PLATFORM_GEMINI` without schema rollback.
