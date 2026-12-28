# Tasks

## 1. Configuration & Visual Reference Data Model

- [x] 1.1 Add optional server-only settings to `backend/config/settings.py` (`VISUAL_EMBEDDING_MODEL_PATH`, `VISUAL_EMBEDDING_MODEL_VERSION`, `VISUAL_EMBEDDING_USE_PGVECTOR`, `PLATFORM_OLLAMA_URL`, `PLATFORM_OLLAMA_VISION_MODEL` default `qwen2.5vl:7b`, `PLATFORM_OLLAMA_TIMEOUT_SECONDS` default `18.0`, `PLATFORM_OLLAMA_MIN_CONFIDENCE` default `0.70`, `PLATFORM_OLLAMA_COOLDOWN_SECONDS` default `60`) and document them in `.env.example`; verify settings import cleanly with safe empty/disabled defaults.
- [x] 1.2 Add `VisualReferenceEmbedding` model and Django migration in `backend/apps/vision/models.py` storing only normalized `embedding_blob` (`float32` bytes), `embedding_dim`, `model_version`, `side`, and canonical reference metadata (`reference_key`, `category`, `series`, `title`) with no workspace/user FKs or raw image blobs; verify `python manage.py makemigrations --check` and `migrate` succeed on SQLite.

## 2. Stage 2B — Local Visual Embedding Engine

- [x] 2.1 Create `backend/apps/vision/embeddings.py` implementing the thread-safe lazy ONNX Runtime embedder (`_EMBEDDER_LOCK` + `60s` retry backoff), `compute_image_embedding(img_bytes) -> list[float] | None`, process-cached NumPy cosine search (with optional `pgvector` acceleration when `VISUAL_EMBEDDING_USE_PGVECTOR=true`), and `format_visual_hints(matches) -> list[str]` for user-prompt RAG injection; verify missing model files and empty indexes degrade cleanly without errors via unit tests in `backend/tests/test_visual_embeddings.py`.
- [x] 2.2 Add management command `backend/apps/vision/management/commands/build_visual_reference_index.py` to idempotently embed a curated manifest/directory of reference images into `VisualReferenceEmbedding` (with optional opt-in `--include-public-certs`), and add unit tests covering idempotent upserts and tenant-safe schema fields.

## 3. Stage 2C — Platform Self-Hosted Ollama VLM Tier

- [x] 3.1 Implement `_identify_with_platform_ollama()` plus Redis circuit-breaker helpers (`vision:platform_ollama:cooldown`, TTL `PLATFORM_OLLAMA_COOLDOWN_SECONDS`) in `backend/apps/vision/services.py`, reusing `_call_ollama_vision()` / `_post_ollama_chat()` and `OLLAMA_ALLOWED_HOSTS` SSRF validation, reserving `>= 8.0s` deadline budget when `PLATFORM_GEMINI_API_KEY` is set, rejecting empty titles or `ai_confidence < PLATFORM_OLLAMA_MIN_CONFIDENCE`, and passing `deadline`/`stage_a_checked` into `_record_vision_success()` for Stage B cert confirmation; verify unit tests cover success, timeout/5xx/connection cooldown, low-confidence escalation, and budget skipping.

## 4. Cascade Wiring, Metering Isolation & Integration Verification

- [x] 4.1 Wire Stage 2B into `identify_images()` in `backend/apps/vision/services.py` (after `LOCAL_CATALOG`/`COLLECTION_LEARNING` and before `OCR_TEXT`/VLM): short-circuit as `VISUAL_EMBEDDING` only when `top1_sim >= 0.90`, `margin >= 0.06`, and `evaluate_confidence_gate()` passes with grounded OCR/barcode fields; otherwise append top-3 visual hints exclusively to the user prompt (preserving byte-stable `IDENTIFICATION_PROMPT` prefix).
- [x] 4.2 Wire Stage 2C ahead of Stage 2A (`_identify_with_platform_gemini()`) for non-BYOK vaults in `identify_images()`, ensuring BYOK vaults bypass both 2C and 2A and that neither `VISUAL_EMBEDDING` nor `PLATFORM_OLLAMA` touches `PlatformVisionUsage`; verify via integration tests in `backend/tests/test_platform_vision.py` and `backend/tests/test_vision_local_first.py` that (a) 2B short-circuits with 0 VLM calls and 0 allowance spent, (b) 2B hints appear only in the user prompt, (c) 2C resolves without spending allowance, (d) 2C failure/cooldown/low-confidence escalates to 2A and charges 1 unit, and (e) BYOK vaults skip 2C and 2A.
- [x] 4.3 Run the vision/platform/OCR test suite and `ruff check` on all touched files, ensuring 0 new lint errors and all relevant tests pass.
- [x] 4.4 Document production rollout env vars for `PLATFORM_OLLAMA_URL`, `PLATFORM_OLLAMA_VISION_MODEL`, and `VISUAL_EMBEDDING_MODEL_PATH` in `docs/OPERATIONS_RUNBOOK.md` and note the matching HomeLab K3S Helm values keys (`~/Projects/Personal/HomeLab-Redo/stackerstash/values.yaml`).

## Workflow follow-up

- Archive the change after implementation and review requirements are satisfied.
- Verify the archived result.
