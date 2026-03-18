# RegTech Platform Documentation

## 1. Purpose

RegTech is a local-first Jordanian **evidence-aware legislative intelligence platform** that combines:

- legislation extraction and structuring
- graph-backed legal retrieval in NebulaGraph
- a FastAPI application backend
- a Next.js law-first browser UI
- PostgreSQL-backed auth, RBAC, chat history, audit, and conflict persistence

The project is intentionally designed so each developer can run the full stack locally with deterministic seed users and a reproducible bootstrap dataset.

The core product posture is law-first: legislation resolution, article search, timeline/history, version comparison, related-law tracing, and provenance-aware outputs. The copilot/chat module is treated as a support layer.

## 2. Current Runtime Architecture

### 2.1 Services

The stack is defined across three compose files:

- `docker-compose.yml`: shared base services and wiring
- `docker-compose.dev.yml`: hot reload and source mounts
- `docker-compose.localprod.yml`: production-like local runtime with immutable images

Runtime services:

| Service | Role | Port |
| --- | --- | --- |
| `front_end` | Next.js UI and same-origin proxy layer | `3000` |
| `nGQL` | FastAPI backend and canonical application API | `8001` |
| `postgres` | Users, roles, permissions, chat, audit, conflict cache | `5432` |
| `nebula-metad` | Nebula metadata | `9559` |
| `nebula-storaged` | Nebula storage | `9779` |
| `nebula-graphd` | Nebula query endpoint | `9669` |
| `embedding_worker` | Background passage embedding worker | internal only |
| `bootstrap` | One-shot local bootstrap job | profile only |

### 2.2 Ownership Boundary

The main architectural change is ownership consolidation.

FastAPI is the single source of truth for:

- authentication
- token verification
- refresh-token rotation
- role and permission resolution
- session CRUD
- assistant chat writes
- admin user management
- audit log reads
- conflict rebuild and reads

Next.js no longer owns business logic for auth or RBAC. Its `/api/v1/...` route handlers are thin transport proxies so the browser stays on one origin and the backend can still issue httpOnly cookies safely.

### 2.3 Law-First Product Layers

The runtime is organized around these layers:

1. legislation corpus and graph storage (`Document`, `Version`, `Section`, `Passage`, relationships)
2. resolution/search services (identifier/title/article-level lookup)
3. legal intelligence services (timeline, article-level diff, related-law tracing, analytical modules)
4. verification/provenance exposure (trace/source metadata and evidence states)
5. support copilot (secondary interaction layer)

### 2.4 Local-First Behavior

By default, every developer has:

- a local PostgreSQL Docker volume
- a local NebulaGraph Docker volume
- local seeded users
- local ingested legislation
- local conflict cache rows

This means user accounts, uploads, and graph data do not automatically propagate across machines.

## 3. Docker and Image Model

### 3.1 Backend Image

[`nGQL/Dockerfile`](./nGQL/Dockerfile) uses:

- `base`
- `deps`
- `dev`
- `runtime`

The backend image installs Python dependencies at build time into `/opt/venv`, copies application code once, and starts directly with `uvicorn`.

### 3.2 Frontend Image

[`front_end/Dockerfile`](./front_end/Dockerfile) uses:

- `deps`
- `builder`
- `dev`
- `runtime`

`localprod` builds a standalone Next.js bundle. `dev` keeps hot reload and source mounts.

### 3.3 Compose Modes

Development:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build -d
```

Local production-like:

```bash
docker compose -f docker-compose.yml -f docker-compose.localprod.yml up --build -d
```

## 4. Configuration

The source of truth for local configuration is [`.env.example`](./.env.example), copied to `.env`.

High-signal variables:

- app: `APP_ENV`, `APP_NAME`
- auth: `JWT_SECRET`, `ACCESS_TOKEN_TTL_SECONDS`, `REFRESH_TOKEN_TTL_SECONDS`, `AUTH_REFRESH_COOKIE_NAME`
- postgres: `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `DB_HOST`, `DB_NAME`
- nebula: `NEBULA_HOST`, `NEBULA_PORT`, `NEBULA_USER`, `NEBULA_PASSWORD`, `NEBULA_SPACE`
- frontend/backend wiring: `NEXT_PUBLIC_API_URL`, `API_INTERNAL_ORIGIN`, `FRONTEND_ORIGIN`, `CORS_ALLOWED_ORIGINS`
- bootstrap: `BOOTSTRAP_DATASET`, `BOOTSTRAP_MAX_DOCUMENTS`

## 5. Auth and RBAC

### 5.1 Canonical Model

PostgreSQL remains the data source for:

- `authz.users`
- `authz.roles`
- `authz.permissions`
- `authz.user_roles`
- `authz.role_permissions`

FastAPI resolves the effective user and permission set on every authenticated request.

### 5.2 Token Model

Access token:

- short-lived HMAC-signed token
- returned in the JSON body
- stored in frontend memory only

Refresh token:

- opaque random token
- hashed and stored in `authz.refresh_tokens`
- rotated on refresh
- delivered as an httpOnly cookie

### 5.3 Canonical Permission Set

- `regulation.read`
- `regulation.upload`
- `assistant.query`
- `audit.read`
- `conflict.read`
- `user.read`
- `user.write`

Recommended effective role mapping:

- `super_admin`: all canonical permissions
- `admin`: `regulation.read`, `regulation.upload`, `assistant.query`, `audit.read`, `conflict.read`, `user.read`
- `viewer`: `regulation.read`, `assistant.query`, `conflict.read`

### 5.4 Frontend Protection

The frontend consumes backend-returned permissions from `/api/v1/auth/me` and uses them for:

- `ProtectedRoute`
- navigation visibility
- feature gating

The frontend no longer derives permissions locally from hard-coded role maps.

## 6. PostgreSQL Model

### 6.1 Core Schemas

- `authz`: users, roles, permissions, sessions, chat, audit, refresh tokens
- `analysis`: persisted graph-native conflicts and rebuild runs

### 6.2 Automatic Chat Partitioning

`authz.chat_messages` remains partitioned by month.

Automation now exists in two places:

- database function `authz.ensure_chat_partition_for(target_ts)`
- backend startup/runtime schema sync, which pre-creates current and next month partitions

Before chat writes, the backend also calls the partition helper, so month rollover should not break persistence.

## 7. NebulaGraph Model

### 7.1 Key Tags

`Document` now carries richer metadata:

- `doc_id`
- `doc_slug`
- `title_ar`
- `title_en`
- `doc_type`
- `doc_number`
- `issue_year`
- `publication_date`
- `effective_date`
- `status`
- `status_normalized`
- `legal_basis_text`
- `primary_topic`
- `primary_topic_ar`

`Version` now carries:

- `version_id`
- `doc_slug`
- `version_number`
- `version_type`
- `effective_from`
- `effective_to`
- `is_current`
- `amendment_doc_id`

`Section` now carries:

- `section_id`
- `version_id`
- `doc_slug`
- `section_label`
- `section_type`
- `section_number`
- `parent_section_id`
- `normalized_text`
- `raw_text`
- `embedding`

`Passage` is now the semantic retrieval unit and carries:

- `passage_id`
- `section_id`
- `doc_slug`
- `version_id`
- `passage_index`
- `section_label`
- `section_type`
- `section_number`
- `parent_section_id`
- `raw_text`
- `normalized_text`
- `content_hash`
- `embedding_model`
- `embedding_status`
- `embedding`

### 7.2 Ingestion

[`nGQL/app/nebula/ingest.py`](./nGQL/app/nebula/ingest.py) now:

- treats `extracting_data/data/structured/docs/` as the canonical source when both docs and summaries exist
- falls back to `extracting_data/data/structured/summaries/` only for slugs missing full JSON
- ingests richer `Document`, `Version`, and `Section` metadata
- chunks section text into `Passage` vertices
- enqueues background embedding jobs into PostgreSQL `analysis.embedding_jobs`
- records ingestion runs in `analysis.ingestion_runs`
- does not block structural ingest on embedding provider latency

This is a progressive backfill model:

- the graph becomes usable immediately after structural ingest
- passage embeddings are computed asynchronously by `embedding_worker`
- query-time semantic retrieval falls back to metadata and keyword retrieval if embeddings are unavailable or rate-limited

## 8. Conflict Engine

### 8.1 Design

The conflict engine is rule-based and graph-native. It reads NebulaGraph documents, versions, sections, and relations, then persists normalized conflict records into PostgreSQL for stable API queries and UI rendering.

### 8.2 Implemented Conflict Types

- `supersession_overlap`
- `circular_relation`
- `contradictory_relation_pair`
- `version_overlap`
- `missing_legal_basis_link`
- `orphan_reference_target`
- `structural_orphan_version`
- `duplicate_identity`

### 8.3 Severity and Scoring

Scoring starts from a base per conflict type and adds weight when:

- involved documents are active/current
- both documents share the same topic
- the relation set is contradictory
- a target document is only a placeholder

Severity mapping:

- `0-39`: `minor`
- `40-69`: `major`
- `70+`: `critical`

### 8.4 Persistence

Conflict records are stored in:

- `analysis.conflicts`
- `analysis.conflict_runs`

This is intentional duplication. NebulaGraph remains the source for analysis, while PostgreSQL gives the UI a stable, filterable store.

Additional frontend rule:

- regulation list and summary cards expose `conflictCount` in the `0..10` range
- analytics endpoints also expose `rawConflictCount` for exact totals

## 9. Self-RAG Assistant

### 9.1 Pipeline Structure

Wave 2 replaces the previous looser assistant flow with a clearer modular pipeline:

- `app/agent/guardrails.py`
- `app/agent/memory.py`
- `app/agent/suggestions.py`
- `app/agent/pipeline.py`
- `app/agent/schemas.py`

The pipeline is intentionally split so each concern is isolated:

1. input assessment and fast-domain guardrails
2. retrieval orchestration
3. answer synthesis
4. output normalization and grounding
5. suggestion generation
6. session memory update
7. streaming/event emission

### 9.2 Input and Output Guardrails

The assistant now performs fast checks before retrieval:

- greeting detection
- off-topic detection
- follow-up detection using recent chat state
- legal-domain signal scoring

Behavior:

- greetings receive a friendly product-aware welcome
- clearly unrelated questions receive a polite scope clarification
- legal or follow-up questions proceed to retrieval

Output guardrails then enforce:

- medium-length answers
- insufficient-context fallback when evidence is empty
- grounding footer with retrieved legislation slugs when applicable

### 9.3 Retrieval and Synthesis

For in-domain questions, the backend runs:

- vector retrieval
- graph traversal retrieval

These execute in parallel and are ranked into a compact evidence set. The backend then synthesizes a single grounded answer from:

- the current question
- the trimmed session history
- persisted session memory
- the top-ranked retrieved evidence

### 9.4 Chat Memory and Suggestions

Every assistant exchange now persists extra conversation context:

- retrieval context
- response metadata
- suggestion payloads
- latency information
- compact session memory in `authz.chat_sessions.metadata`

This lets follow-up questions use prior context without forcing the user to restate the law name every time.

Suggestions are generated from the question and retrieved evidence and can include:

- follow-up prompts
- summary prompts
- full-text prompts
- conflict-check prompts

### 9.5 Streaming Model

The assistant now supports `POST /api/v1/assistant/chat/stream`.

The stream is NDJSON-based and emits:

- early `status` events
- `delta` events
- a final `done` event
- a final `persisted` event after the database write completes

Latency target:

- the first streaming event should appear quickly, normally within the first few seconds
- if token streaming is unavailable from the model layer, the backend falls back to fast block streaming rather than waiting for one large final response

## 10. API Surface

### 10.1 Auth

- `POST /api/v1/auth/login`
- `POST /api/v1/auth/register`
- `POST /api/v1/auth/refresh`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/me`

### 10.2 Assistant

- `GET /api/v1/assistant/sessions`
- `POST /api/v1/assistant/sessions`
- `GET /api/v1/assistant/sessions/{sessionId}/messages`
- `DELETE /api/v1/assistant/sessions/{sessionId}`
- `POST /api/v1/assistant/chat`
- `POST /api/v1/assistant/chat/stream`

### 10.3 Admin, Audit, and Dashboard

- `GET /api/v1/admin/users`
- `POST /api/v1/admin/users`
- `PATCH /api/v1/admin/users/{userId}`
- `DELETE /api/v1/admin/users/{userId}`
- `GET /api/v1/audit-logs`
- `GET /api/v1/dashboard/stats`
- `GET /api/v1/dashboard/recent-audits`

### 10.4 Legislation and Upload

- `GET /api/v1/legislation`
- `GET /api/v1/legislation/{doc_slug}`
- `GET /api/v1/regulations`
- `POST /api/v1/regulations/upload`

### 10.5 Conflicts

- `GET /api/v1/conflicts`
- `GET /api/v1/conflicts/graph`
- `POST /api/v1/conflicts/rebuild`

## 11. Local Bootstrap Strategy

### 11.1 Goal

Every developer should be able to start from:

- the same Docker topology
- the same seeded users
- the same deterministic sample legislation set
- the same bootstrap command

while still keeping all data local to their own machine.

### 11.2 Bootstrap Paths

Shell wrapper:

```bash
./scripts/bootstrap-local.sh sample
```

Python entry point:

```bash
docker compose exec -T nGQL python scripts/bootstrap_local_data.py --dataset sample --max-documents 0
```

Datasets:

- `sample`: [`tests/fixtures/structured_seed`](./tests/fixtures/structured_seed)
- `full`: [`extracting_data/data/structured`](./extracting_data/data/structured)

## 12. Testing

Test suites live in:

- [`tests/smoke`](./tests/smoke)
- [`tests/unit`](./tests/unit)

Covered flows:

- frontend/backend startup
- auth login and `/auth/me`
- unauthorized/forbidden behavior
- regulations listing
- assistant session + chat persistence
- assistant streaming persistence
- audit log read
- dashboard stats
- bootstrap script execution
- conflict rebuild/list/graph
- guardrails, memory, suggestions, auth token logic, self-RAG pipeline behavior, and conflict engine rules

Run smoke only:

```bash
./scripts/smoke-local.sh
```

Run the full suite:

```bash
./scripts/test-local.sh
```

Latest Wave 2 verification on March 16, 2026:

- `135` tests passed

## 13. Main Maintenance Entry Points

Primary files for future work:

- [`docker-compose.yml`](./docker-compose.yml)
- [`docker-compose.dev.yml`](./docker-compose.dev.yml)
- [`docker-compose.localprod.yml`](./docker-compose.localprod.yml)
- [`nGQL/app/main.py`](./nGQL/app/main.py)
- [`nGQL/app/agent/pipeline.py`](./nGQL/app/agent/pipeline.py)
- [`nGQL/app/agent/guardrails.py`](./nGQL/app/agent/guardrails.py)
- [`nGQL/app/auth/service.py`](./nGQL/app/auth/service.py)
- [`nGQL/app/db/schema_sync.py`](./nGQL/app/db/schema_sync.py)
- [`nGQL/app/conflicts/engine.py`](./nGQL/app/conflicts/engine.py)
- [`nGQL/app/api/dashboard.py`](./nGQL/app/api/dashboard.py)
- [`front_end/src/server/proxy.ts`](./front_end/src/server/proxy.ts)
- [`front_end/src/app/(platform)/assistant/page.tsx`](./front_end/src/app/(platform)/assistant/page.tsx)
- [`front_end/src/app/(platform)/admin/page.tsx`](./front_end/src/app/(platform)/admin/page.tsx)
- [`tests/smoke/conftest.py`](./tests/smoke/conftest.py)
- [`tests/unit/test_pipeline.py`](./tests/unit/test_pipeline.py)

## 14. Known Limitations

- Conflict analysis is graph-native but still rule-based; it does not yet perform deep semantic contradiction extraction across article text.
- The upload path still rebuilds conflicts at coarse granularity after ingestion.
- Local production-like mode is still a developer convenience, not a hardened internet-facing production deployment.
- NebulaGraph query robustness still depends on the local Nebula version supporting the tag and edge syntax used by schema init.
- If the model backend does not expose token-level streaming for a given configuration, the assistant falls back to fast block streaming instead of true token streaming.
- Embedding availability still depends on the configured Gemini embedding model and credentials.

## 15. Scope Boundaries (Final Submission)

Implemented in current scope:

- law/title resolver and article-level legal search
- law summary, timeline/history, related-law tracing
- version comparison with article-change output when source versions exist
- evidence/provenance visibility and verification-state signaling

Not claimed in current scope:

- full judicial integration
- full government service integration
- real-time nationwide operational impact/compliance analytics

## 16. Future Work

- judicial case-linkage and precedent context
- executive procedures and service-layer linkage
- broader regulatory relationship graph coverage
- stronger evidence coverage analytics across legal domains
