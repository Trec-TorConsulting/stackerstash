# auto-sort-classification Delta Specification

## MODIFIED Requirements

### Requirement: Local-first background execution without cloud dependency
The system SHALL execute all `auto_sort` item and workspace classification jobs via Celery tasks (eliminating the `threading.Thread(..., daemon=True)` fallback in `_dispatch_background`), configured with `acks_late=True`, `soft_time_limit`, `time_limit`, `autoretry_for` with `retry_backoff=True` and `max_retries=3`, and JSON-only task serialization, while never auto-creating global `TaxonomyNode` rows from untrusted LLM output.

#### Scenario: Auto-sort dispatches via Celery with retry and timeout guarantees
- **WHEN** an item is created or bulk re-sort is triggered in a workspace with Auto-Sort enabled
- **THEN** `_dispatch_background` enqueues the Celery task with `acks_late=True`, explicit `soft_time_limit`/`time_limit`, and exponential retry backoff without spawning a web-worker daemon thread

#### Scenario: Item created via intake or import triggers background sort
- **WHEN** a user creates an item manually, via camera/upload intake, or via CSV import in a workspace with auto-sort enabled
- **THEN** the item is saved immediately and a background task populates `sort_category` and `sort_subcategory`

#### Scenario: Cloud providers are unconfigured or disabled
- **WHEN** auto-sort runs in an environment with no Gemini or external cloud API key configured
- **THEN** the system completes classification using local deterministic rules (and local Ollama if configured)
