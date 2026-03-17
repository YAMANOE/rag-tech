<<<<<<< HEAD
# RegTech Platform

RegTech is a local-first Jordanian legislation platform built with:

- `front_end`: Next.js 14 UI
- `nGQL`: FastAPI backend
- `postgres`: auth, RBAC, chat history, audit, and conflict cache
- `nebula-graphd`: legislation graph and retrieval store

The stack stays fully local on each developer machine. PostgreSQL and NebulaGraph are not shared unless you explicitly point them at external services.
=======
# RegTech Platform — Full Merge Reference (Exhaustive)

This document is intentionally exhaustive for codebase merging.
It consolidates implementation-level behavior across:

- `extracting_data` (scrape → parse → clean → structure)
- `nGQL` (FastAPI + LangGraph + NebulaGraph + PostgreSQL)
- `front_end` (Next.js API proxies + assistant UX + legislation viewer)
- `user_history_database` (authz/session/message/audit schema)

If two branches diverge, treat this README as the contract checklist.
>>>>>>> origin/khaled

## What Changed

<<<<<<< HEAD
This repo now runs with:

- prebuilt multi-stage Docker images
- split compose files for `dev` and `localprod`
- FastAPI as the canonical auth/RBAC backend
- frontend API routes reduced to thin proxy handlers
- automatic PostgreSQL monthly chat partition creation
- a graph-native conflict engine backed by NebulaGraph and persisted in PostgreSQL
- passage-layer retrieval over full laws from `extracting_data/data/structured/docs`
- background embedding jobs processed by `embedding_worker`
- bootstrap and smoke scripts for reproducible local setup
=======
## 1) Repository Scope & Runtime Architecture

### 1.1 Subsystems

1. **Extraction pipeline (`extracting_data`)**
   - Produces structured legal artifacts under `extracting_data/data/structured/`.
   - Uses `polars` runtime dependency (not `pandas`).
   - **Scraping strategy:** Employs an AngularJS monkey-patching technique to capture raw metadata and detail URLs from the LOB website's `$scope` without pre-known URLs.

2. **Backend (`nGQL`)**
   - FastAPI app on `:8001`.
   - Startup initializes Nebula schema (non-fatal if unavailable).
   - Uses LangGraph agent with tools:
     - `vector_search`
     - `keyword_search`
     - `chronology_checker`
     - `conflict_checker`
     - `graph_traversal`
   - **Observability:** Provides an SSE (Server-Sent Events) stream for real-time application logs and audit events.

3. **Frontend (`front_end`)**
   - Next.js app on `:3000`.
   - Uses server API routes as BFF/proxy to backend.
   - Adds fallback paths to structured files for legislation browsing when upstream is empty/unavailable.

4. **History/Auth DB (`user_history_database`)**
   - PostgreSQL-backed users, roles, permissions, chat sessions/messages, and audits.

### 1.2 Service Graph (Compose)

- `nGQL` depends on: `postgres`, `nebula-graphd`, `redis`, `rabbitmq`.
- `front_end` depends on: `nGQL`.
- Nebula stack: `nebula-metad`, `nebula-storaged`, `nebula-graphd`.
- Caching/broker: `redis`, `rabbitmq`.

### 1.3 Ports

- Frontend: `3000`
- Backend: `8001`
- PostgreSQL: `5432`
- Nebula Graphd: `9669`
- Nebula Metad: `9559`
- Nebula Storaged: `9779`
- Redis: `6379`
- RabbitMQ: `5672` (and `15672` UI)
>>>>>>> origin/khaled

## Wave 2 Highlights

<<<<<<< HEAD
Wave 2 adds the main assistant and UX upgrades:

- a modular self-RAG assistant pipeline with fast input/output guardrails
- greeting handling and polite off-topic rejection before retrieval
- medium-length grounded answers instead of overly short or long replies
- streaming assistant responses through `POST /api/v1/assistant/chat/stream`
- per-session memory persisted in PostgreSQL and reused inside each chat
- follow-up suggestion chips, summary prompts, and full-text suggestion actions
- real admin analytics and improved audit/chat experience
- regulation conflict counts clamped to the `0..10` UI range while raw counts remain available in analytics

Implementation details are documented in [`docs/WAVE_2_UPDATES.md`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/docs/WAVE_2_UPDATES.md).

## Repository Layout

```text
Code/
├── docker-compose.yml
├── docker-compose.dev.yml
├── docker-compose.localprod.yml
├── .env.example
├── requirements/
├── scripts/
├── tests/
├── extracting_data/
├── front_end/
├── nGQL/
└── user_history_database/
```

## Prerequisites

- Docker Desktop with Compose v2
- `.env` copied from `.env.example`
- `GOOGLE_API_KEY` only if you want live Gemini chat or embeddings

If `GOOGLE_API_KEY` is missing, ingestion still works in no-embedding mode.

## Environment Setup
=======
## 2) Root Dependencies (single `requirements.txt`)

Primary runtime stack:

- FastAPI, Uvicorn, SQLAlchemy async, AsyncPG
- Nebula Python client (`nebula3-python`)
- LangChain + LangGraph + Google GenAI
- `pdfplumber` for PDF extraction
- `redis` and `celery`
- Extraction dependencies include `polars`, Playwright, BeautifulSoup, regex, pyarabic, yaml, loguru

Important merge rule:

- Keep `polars` and do not revert back to `pandas`.

---

## 3) Environment Variables (Backend Contract)

Backend settings are defined in `nGQL/app/core/config.py` via Pydantic `BaseSettings` loaded from root `.env`.

### 3.1 Core app/auth

- `APP_NAME`
- `APP_ENV`
- `JWT_SECRET`
- `JWT_ALLOW_LEGACY_UNSIGNED_DEV`

### 3.2 PostgreSQL

- `DB_HOST`
- `DB_PORT`
- `DB_NAME`
- `DB_USER`
- `DB_PASSWORD`

### 3.3 NebulaGraph

- `NEBULA_HOST`
- `NEBULA_PORT`
- `NEBULA_USER`
- `NEBULA_PASSWORD`
- `NEBULA_SPACE`
- `NEBULA_STORAGED_HOST`
- `NEBULA_STORAGED_PORT`
- `NEBULA_SECTION_EMBEDDING_DIM` (default `768`)
- `NEBULA_SECTION_SCAN_LIMIT` (default `20000`)

### 3.4 LLM/Embedding behavior

- `GOOGLE_API_KEY`
- `GEMINI_MODEL`
- `GEMINI_QUOTA_SAFE_MODE`
- `GEMINI_FORCE_TOOLS_FIRST`
- `GEMINI_ENABLE_FALLBACK_MODELS`
- `GEMINI_MAX_RETRIES`
- `API_MIN_INTERVAL_SECONDS`
- `DISABLE_EMBEDDINGS`
- `EMBEDDING_FAILURE_BACKOFF_SECONDS`
- `EMBEDDING_MODEL_CANDIDATES`

### 3.5 Ingestion strictness and rate control

- `INGESTION_EMBEDDING_BATCH_SIZE`
- `INGESTION_EMBEDDING_MIN_INTERVAL_SECONDS`
- `INGESTION_EMBEDDING_RETRY_ATTEMPTS`
- `INGESTION_EMBEDDING_RETRY_DELAY_SECONDS`
- `INGESTION_REQUIRE_EMBEDDINGS` (strict mode switch)

### 3.6 Search weighting

- `SEARCH_SEMANTIC_WEIGHT` (default `0.8`)
- `SEARCH_KEYWORD_WEIGHT` (default `0.2`)

### 3.7 Security/access keyword filters

- `SENSITIVE_DOC_KEYWORDS`
- `DRAFT_DOC_KEYWORDS`

### 3.8 Caching/queue

- `REDIS_URL`
- `CHAT_CACHE_TTL_SECONDS`
- `CELERY_BROKER_URL`
- `CELERY_RESULT_BACKEND`

---

## 4) Authentication & Authorization Contract

## 4.1 Middleware scope

`nGQL/app/api/authz_middleware.py` protects:

- `/api/v1/chat`
- `/api/v1/legislation` (and subpaths)

Behavior:

- Requires bearer token.
- Decodes token and sets:
  - `request.state.auth_user_id`
  - `request.state.auth_email`
- For `/api/v1/chat`, additionally enforces permission `chatbot.query`.

## 4.2 Chat endpoint user consistency

`/api/v1/chat` checks token user vs payload `user_id`; mismatch returns `403`.

## 4.3 Legislation access gating

For list/detail/relations/conflicts/versions:

- Draft docs require `legislation.draft.read`
- Sensitive docs require `legislation.sensitive.read`

Classification is keyword-based over `doc_slug + title_ar + title_en`.
>>>>>>> origin/khaled

Create your local env file:

<<<<<<< HEAD
```bash
cp .env.example .env
```
=======
## 5) Backend API Surface (current)

### 5.1 Health
>>>>>>> origin/khaled

- `GET /health` → `{ "status": "ok" }`

<<<<<<< HEAD
- Auth: `JWT_SECRET`, `ACCESS_TOKEN_TTL_SECONDS`, `REFRESH_TOKEN_TTL_SECONDS`
- PostgreSQL: `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`
- App DB: `DB_NAME`, `DB_USER`, `DB_PASSWORD`
- Nebula: `NEBULA_USER`, `NEBULA_PASSWORD`, `NEBULA_SPACE`
- Frontend/backend wiring: `NEXT_PUBLIC_API_URL`, `API_INTERNAL_ORIGIN`
- Bootstrap: `BOOTSTRAP_DATASET`, `BOOTSTRAP_MAX_DOCUMENTS`

## Docker Modes

### Development mode

Hot reload, source mounts, and debuggable containers:
=======
### 5.2 Chat

- `POST /api/v1/chat`

Request model:

- `user_id` (UUID string)
- `session_id` (UUID string)
- `message` (1..10000)
- `history` (capped to last 50)

Response model:

- `reply: string`
- `sources: string[]`
- `resources: {doc_slug, section_label, excerpt}[]`
- `session_title: string`

Runtime behavior:

1. Validates UUIDs.
2. Enforces `chatbot.query`.
3. Loads prior DB history + request history.
4. Uses Redis cache key = SHA256(`normalized_user_id::normalized_message`).
5. On miss, runs agent and caches `{reply, sources, resources}`.
6. Persists user + assistant messages with metadata/resources.
7. Auto-generates session title from first message/reply if empty or `Summarize`.
8. Logs audit success/denial.

### 5.3 Legislation

- `GET /api/v1/legislation`
- `GET /api/v1/legislation/{doc_slug}`
- `GET /api/v1/legislation/{doc_slug}/relations`
- `GET /api/v1/legislation/{doc_slug}/conflicts`
- `GET /api/v1/legislation/{doc_slug}/versions`

These endpoints are merge-critical because they expose legal connectivity and conflict discoverability directly.

### 5.4 Upload

- `POST /api/v1/regulations/upload`

Important invariants:

- Accepts **PDF only** (`.pdf`), max 20 MB.
- Extracts text with `pdfplumber`.
- Builds minimal parsed structure heuristically from paragraph splitting.
- Runs cleaner → structurer → validator.
- Performs **targeted synchronous ingestion** (`ingest_single_document`) and waits for completion.

### 5.5 Stream (Observability)

- `GET /api/v1/stream/logs`

Provides an SSE (Server-Sent Events) stream of:
- `event: log` (Application logs captured from `QueueLogHandler`)
- `event: audit` (Database audit logs from `authz.audit_logs`)

---

## 6) Chat Persistence Contract (PostgreSQL)

Implemented in `nGQL/app/db/repository.py`.

### 6.1 Message ordering

Assistant timestamp = user timestamp + 1 microsecond to stabilize ordering.

### 6.2 Message metadata

Assistant message stores:

- `retrieval_context = {"resources": [...]}`
- `response_metadata = {"agent": "langgraph-gemini-flash", "sources": [...]}`

### 6.3 Permission utility

Generic `has_permission(session, user_id, permission_code)` is used across chat and legislation APIs.

---

## 7) Agent/LLM Orchestration Contract

Implemented in `nGQL/app/agent/graph.py` + `nGQL/app/agent/tools.py`.

### 7.1 Tools-first execution

When `GEMINI_FORCE_TOOLS_FIRST=true`, tool calls are forced in this order:

1. `vector_search`
2. `keyword_search`
3. `chronology_checker`
4. `conflict_checker`
5. `graph_traversal`

This order is significant for merge consistency.

### 7.2 Language-aware response policy

- Detects Arabic vs English from user messages.
- If generation unavailable, fallback synthesis is returned in user language.

### 7.3 Resource extraction

Agent output includes deduplicated `resources` used by frontend chips/reference viewer.

### 7.4 Model fallback behavior

- Supports model candidate switching when enabled.
- On quota errors, enters retrieval-only fallback mode.

---

## 8) Retrieval Contract (Nebula)

Implemented in `nGQL/app/nebula/retrieval.py`.

### 8.1 Connection management

- Uses singleton `ConnectionPool` (thread-safe lock).
- Releases sessions per call; does not close pool per query.

### 8.2 Hybrid retrieval

- `vector_search` merges semantic + keyword.
- Weighted rank formula uses normalized settings weights (`0.8/0.2` default).
- Semantic query is augmented with EN→AR legal hints for English questions.

### 8.3 Vector fallback chain

Semantic retrieval attempts:

1. Nebula vector lookup with index
2. Nebula vector sort without index
3. Section scan + local cosine computation over stored JSON embeddings

### 8.4 Graph discoverability queries

- `query_document_chronology(doc_slug)` on edges: `AMENDS|SUPERSEDES|REPEALS`
- `query_document_relations(doc_slug, edge_types?)`
- `query_document_conflicts(doc_slug)` hard-filtered to `AMENDS|REPEALS|SUPERSEDES`
- `query_document_versions(doc_slug)` returns versions and section linkage

These are explicit merge-sensitive additions for legal version connectivity/conflict exploration.

---

## 9) Nebula Schema Contract

Defined in `nGQL/app/nebula/schema_init.py`.

### 9.1 Tags

- `Document(doc_id, doc_slug, title_ar, title_en)`
- `Version(version_id, version_label, issue_date)`
- `Section(section_id, doc_slug, section_label, normalized_text, raw_text, embedding FIXED_STRING(...))`
- `Entity(entity_id, name_ar, entity_type)`
- `Topic(topic_id, name_ar, name_en)`

### 9.2 Edges

- `HAS_VERSION`
- `HAS_SECTION`
- `ISSUED_BY`
- `APPLIES_TO`
- `HAS_TOPIC`
- `AMENDS`
- `REPEALS`
- `BASED_ON`
- `IMPLEMENTS`
- `SUPPLEMENTS`
- `SUPERSEDES`
- `REFERS_TO`

### 9.3 Indexes

- `document_slug_index`
- `section_slug_index`
- `section_embedding_index` (tries HNSW syntaxes, then fallback create)

---

## 10) Ingestion Contract (Strict Embedding Integrity)

Implemented in `nGQL/app/nebula/ingest.py` + `nGQL/ingest_structured_data.py`.

### 10.1 Input discovery behavior

- Prefers full docs (`docs/*.json`) over summaries.
- Falls back to summaries if full docs absent.
- Can ingest a single document by `doc_slug` (`ingest_single_document`).

### 10.2 Strict mode behavior

When `INGESTION_REQUIRE_EMBEDDINGS=true`:

- Missing/invalid vector dimensions raise hard failure.
- Post-run integrity scan verifies all section embeddings.
- No silent acceptance of `[]` embeddings.

### 10.3 Embedding resilience behavior

- Uses configurable model candidates.
- Skips unsupported models on `404`.
- Retries quota/rate-limited calls with configured attempts/delay in strict mode.
- If non-strict, may disable embeddings for rest of run after provider failures.

### 10.4 Full ingestion CLI

`nGQL/ingest_structured_data.py`:

- Async wrapper calls:
  - `init_nebula_schema`
  - `StructuredGraphIngestor.ingest_directory`
- Args:
  - `--structured-dir`
  - `--max-documents` (`0` = all)
  - `--embedding-min-interval-seconds`
  - `--embedding-batch-size`

---

## 11) Graph Integrity Audit Script

`nGQL/scripts/audit_graph_integrity.py` performs objective checks:

- document count
- version count
- section count
- orphan versions (no `HAS_VERSION` parent)
- orphan sections (no `HAS_SECTION` parent)
- invalid embeddings (`[]` or empty)
- conflict edge count (`AMENDS|REPEALS|SUPERSEDES`)
- all relation edge count

Outputs JSON:

- `ok` boolean
- `checks` map

Optional scope: `--doc-slug`.

---

## 12) Frontend Merge Contracts

### 12.1 Assistant proxy route

`front_end/src/app/api/v1/assistant/chat/route.ts`:

- Forwards `Authorization` to backend.
- Maps backend `resources` into UI `references` with:
  - `docSlug`
  - `sectionLabel`
  - `excerpt`
- Retrieves latest 2 messages ordered by:
  - `created_at DESC, message_id DESC`

### 12.2 Session routes

- Session create default title is empty string (`""`), not forced summary title.
- Message listing route maps assistant `retrieval_context.resources` into UI references.

### 12.3 API type contracts

`ReferenceDoc` includes:

- `docSlug?: string`
- `sectionLabel?: string`

Do not remove these fields; they power reference-focused viewing.

### 12.4 Legislation proxy fallback

`front_end/src/app/api/v1/legislation/route.ts`:

- First tries backend `/api/v1/legislation` with auth header.
- If empty/unavailable, loads `extracting_data/data/structured/documents_index.json`.

`front_end/src/app/api/v1/legislation/[doc_slug]/route.ts`:

- First tries backend detail with auth header.
- If no sections/upstream failure, loads `extracting_data/data/structured/docs/{doc_slug}.json`.

### 12.5 Legislation viewer behavior

`front_end/src/components/ui/LegislationViewer.tsx`:

- If opened from reference chips (`fromReference=true`):
  1. Try exact section-label match.
  2. Else try excerpt-snippet match.
  3. Else show synthetic single excerpt block.
  4. Else fallback to first 3 sections.
- If not from reference, show full sections.

This is intentional UX to show *retrieved evidence* rather than full law dump when user opens a citation.

---

## 13) Startup & Runtime Commands

### 13.1 Docker compose full stack
>>>>>>> origin/khaled

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build -d
```

<<<<<<< HEAD
### Local production-like mode

Prebuilt runtime images, no source mounts, no reload:

```bash
docker compose -f docker-compose.yml -f docker-compose.localprod.yml up --build -d
```

## Bootstrap Local Data

Once the stack is up, load a deterministic local dataset:

```bash
./scripts/bootstrap-local.sh sample
```

Load the full structured dataset instead:

```bash
./scripts/bootstrap-local.sh full
```

What bootstrap does:

- syncs runtime PostgreSQL schema
- initializes NebulaGraph schema
- ensures current and next month chat partitions
- ingests the chosen dataset into NebulaGraph
- treats `structured/docs` as canonical and `structured/summaries` as fallback only
- creates `Passage` vertices and enqueues background embedding jobs
- rebuilds and persists graph-native conflicts

The `sample` dataset lives in [`tests/fixtures/structured_seed`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/tests/fixtures/structured_seed) and is suitable for fast onboarding and smoke tests.

The full dataset now uses a progressive ingest model:

- structure and metadata are available immediately after ingest
- the assistant can retrieve metadata, sections, and passage text right away
- embedding backfill continues asynchronously through `embedding_worker`
- if Gemini embedding quota is unavailable, jobs stay pending or blocked without slowing down the app

## Main URLs

- Frontend: `http://127.0.0.1:3000`
- Backend health: `http://127.0.0.1:8001/health`
- Backend legislation list: `http://127.0.0.1:8001/api/v1/legislation`

## Seeded Accounts

Fresh PostgreSQL bootstrap creates:

| Role | Email | Password |
| --- | --- | --- |
| Super Admin | `superadmin@regtech.gov.jo` | `SuperAdmin123!` |
| Admin | `admin1@regtech.gov.jo` | `Admin12345!` |
| Viewer | `viewer1@regtech.gov.jo` | `Viewer12345!` |

## Auth and RBAC

FastAPI is now the single source of truth for:

- login
- register
- refresh
- logout
- current-user lookup
- permission enforcement
- admin user management

Canonical permissions:

- `regulation.read`
- `regulation.upload`
- `assistant.query`
- `audit.read`
- `conflict.read`
- `user.read`
- `user.write`

The frontend keeps the access token in memory and uses an httpOnly refresh-token cookie issued by the backend.

## API Surface

FastAPI owns the application APIs:

- `POST /api/v1/auth/login`
- `POST /api/v1/auth/register`
- `POST /api/v1/auth/refresh`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/me`
- `GET /api/v1/assistant/sessions`
- `POST /api/v1/assistant/sessions`
- `GET /api/v1/assistant/sessions/{sessionId}/messages`
- `DELETE /api/v1/assistant/sessions/{sessionId}`
- `POST /api/v1/assistant/chat`
- `POST /api/v1/assistant/chat/stream`
- `GET /api/v1/admin/users`
- `POST /api/v1/admin/users`
- `PATCH /api/v1/admin/users/{userId}`
- `DELETE /api/v1/admin/users/{userId}`
- `GET /api/v1/audit-logs`
- `GET /api/v1/dashboard/stats`
- `GET /api/v1/dashboard/recent-audits`
- `GET /api/v1/legislation`
- `GET /api/v1/legislation/{doc_slug}`
- `GET /api/v1/regulations`
- `POST /api/v1/regulations/upload`
- `GET /api/v1/conflicts`
- `GET /api/v1/conflicts/graph`
- `POST /api/v1/conflicts/rebuild`
- `GET /api/v1/stream/logs`

The Next.js API routes still exist, but only as same-origin transport proxies.

## Legal Intelligence v2 APIs

Wave vNext introduces a parallel `/api/v2` layer (without breaking `/api/v1`):

- `POST /api/v2/amendment-impact/analyze`
- `GET /api/v2/amendment-impact/runs/{run_id}`
- `GET /api/v2/amendment-impact/laws/{doc_slug}`
- `GET /api/v2/time-machine/laws/{doc_slug}`
- `GET /api/v2/time-machine/as-of`
- `GET /api/v2/time-machine/diff`
- `POST /api/v2/obligations/extract`
- `GET /api/v2/obligations`
- `POST /api/v2/obligations/{obligation_id}/review`
- `POST /api/v2/conflicts/analyze`
- `GET /api/v2/conflicts`
- `GET /api/v2/conflicts/{conflict_id}/explain`
- `POST /api/v2/drafting/review`
- `POST /api/v2/simulations/what-if`

Frontend integration contract for these endpoints is documented in [`KA_wave.md`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/KA_wave.md).

## Conflict Engine

Conflicts are now graph-native. Detection reads NebulaGraph metadata and edges, then persists normalized conflict records into PostgreSQL `analysis.conflicts`.

Implemented conflict families:

- `supersession_overlap`
- `circular_relation`
- `contradictory_relation_pair`
- `version_overlap`
- `missing_legal_basis_link`
- `orphan_reference_target`
- `structural_orphan_version`
- `duplicate_identity`

Frontend regulation cards and analytics pages expose conflict intensity differently:

- regulation list `conflictCount` is clamped to `0..10`
- analytics keeps both `conflictCount` and `rawConflictCount`

## Assistant Runtime

The assistant now follows a fast self-RAG flow:

1. input guardrails classify the request as greeting, legal query, follow-up, or off-topic
2. greetings and off-topic questions are answered immediately without retrieval
3. in-domain questions run parallel vector and graph retrieval
4. the backend synthesizes a medium-length grounded answer
5. output guardrails apply insufficient-context fallback and grounding footer behavior
6. the backend persists session memory, suggestions, retrieval context, and latency

Streaming behavior:

- the stream emits early status events before heavy work starts
- when model chunk streaming is available, the UI receives incremental deltas
- when token streaming is unavailable or fails, the backend falls back to fast block streaming
- the first visible stream event should appear well before the full answer is finished

## Smoke Tests

Run smoke tests against a running stack:

```bash
./scripts/smoke-local.sh
```

Covered flows:

- frontend/backend startup
- login and `/auth/me`
- permission rejection
- legislation listing
- chat session creation and message persistence
- streaming chat persistence
- audit logging
- dashboard analytics
- bootstrap and conflict rebuild
- conflict list and graph endpoints

## Full Test Suite

Run the full backend-driven suite against the running stack:

```bash
./scripts/test-local.sh
```

Current Wave 2 verification result on March 16, 2026:

- `135` tests passed

The suite includes smoke coverage plus unit coverage for:

- guardrails
- session memory
- suggestion generation
- token handling
- auth service logic
- self-RAG pipeline behavior
- graph-native conflict detection

## Common Operations

Start dev stack:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build -d
```

Start local-prod stack:

```bash
docker compose -f docker-compose.yml -f docker-compose.localprod.yml up --build -d
```

Stop containers:

```bash
docker compose down
```

Reset local data:

```bash
docker compose down -v
```

Rebuild conflicts manually:

```bash
docker compose exec -T nGQL python scripts/rebuild_conflicts.py
```

## Troubleshooting

### Assistant returns `لا تتوفر بيانات كافية في قاعدة المعرفة.`

Your local graph is empty or weakly populated. Run:

```bash
./scripts/bootstrap-local.sh sample
```

or:

```bash
./scripts/bootstrap-local.sh full
```

### A teammate's users or graph data are missing locally

That is expected. Each developer has local Docker volumes by default.

### New month starts and chat writes fail

That should now be handled automatically by `authz.ensure_chat_partition_for(...)` plus backend startup/schema sync. If it still fails, inspect PostgreSQL logs and rerun bootstrap.
=======
### 13.2 Backend health

```bash
curl -s http://127.0.0.1:8001/health
```

### 13.3 Ingest all structured docs

```bash
cd nGQL
PYTHONPATH=. python ingest_structured_data.py \
  --structured-dir ../extracting_data/data/structured \
  --max-documents 0 \
  --embedding-batch-size 8 \
  --embedding-min-interval-seconds 4.0
```

### 13.4 Reset Nebula Space

```bash
cd nGQL
PYTHONPATH=. python scripts/reset_nebula_space.py --space regtech
```

### 13.5 Verify DB Link (Auth/History)

```bash
cd nGQL
PYTHONPATH=. python scripts/verify_history_db_link.py
```

### 13.6 Automated Post-Ingest Watcher

```bash
./auto_post_ingest.sh
```

### 13.7 Run graph integrity audit

```bash
cd nGQL
PYTHONPATH=. python scripts/audit_graph_integrity.py
```

Scoped:

```bash
cd nGQL
PYTHONPATH=. python scripts/audit_graph_integrity.py --doc-slug law-2025-10
```

---

## 14) Deep-Dive Documentation

For exhaustive technical details on specific subsystems, see:

- **Extraction Architecture:** `extracting_data/ARCHITECTURE.md`
- **AuthZ Database Integration:** `user_history_database/docs/authz-database-integration.md`
- **Chat History Retention Policy:** `user_history_database/docs/chat-history-retention.md`

---

## 15) Merge Checklist (No-Omission)

When merging with another branch, explicitly verify all items:

1. **Dependencies**
   - `polars` present, `pandas` not reintroduced.
   - `redis` and `celery` remain in root `requirements.txt`.

2. **Auth middleware**
   - `app.middleware("http")(authz_middleware)` still registered in backend main app.

3. **Chat contract**
   - Response includes `resources`.
   - Cache key remains user-scoped hash.
   - Token/user mismatch check remains.
   - Dynamic title generation remains.

4. **DB persistence contract**
   - assistant retrieval_context/resources storage remains.
   - assistant timestamp microsecond offset remains.

5. **Retrieval contract**
   - hybrid `vector+keyword` weighted merge remains.
   - EN query augmentation remains.
   - singleton Nebula pool remains.

6. **Conflict/version discoverability**
   - `query_document_relations`, `query_document_conflicts`, `query_document_versions` remain.
   - API endpoints `/relations`, `/conflicts`, `/versions` remain.
   - `conflict_checker` tool remains bound in agent graph.

7. **Ingestion strictness**
   - `INGESTION_REQUIRE_EMBEDDINGS` support remains.
   - `_validate_embeddings_or_raise` and `_verify_embedding_integrity` remain.
   - `ingest_single_document` remains and upload uses it.

8. **Upload behavior**
   - PDF-only restriction remains.
   - Upload waits for targeted ingest completion.

9. **Frontend citation UX**
   - references mapping includes `docSlug` and `sectionLabel`.
   - legislation viewer reference-focused behavior remains.
   - proxy fallbacks to structured files remain.

10. **Audit script**
   - `scripts/audit_graph_integrity.py` kept and runnable.
>>>>>>> origin/khaled

### Frontend auth looks logged out after refresh

<<<<<<< HEAD
Check:

- backend `/api/v1/auth/refresh` returns `200`
- the refresh cookie is present
- `JWT_SECRET` is set consistently in `.env`
=======
## 16) Known Operational Realities

- Embedding providers can hit `404` for deprecated models and `429` for quota; code handles this with fallback/retry logic.
- Strict ingestion mode intentionally fails on invalid embeddings instead of silently ingesting broken vectors.
- Backend may start even if Nebula is temporarily unavailable (schema init warning), but retrieval endpoints need Nebula reachable.
>>>>>>> origin/khaled

## More Detail

<<<<<<< HEAD
See:

- [`docs/PROJECT_DOCUMENTATION.md`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/docs/PROJECT_DOCUMENTATION.md)
- [`docs/WAVE_2_UPDATES.md`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/docs/WAVE_2_UPDATES.md)
=======
## 17) Seeded Accounts (fresh DB init)

- `superadmin@regtech.gov.jo` / `SuperAdmin123!`
- `admin1@regtech.gov.jo` / `Admin12345!`
- `viewer1@regtech.gov.jo` / `Viewer12345!`

---

## 18) Final Note for Your Friend (Merger)

If you can only keep one thing during merge conflict resolution, preserve contracts in sections **4 → 12** above first.
Those sections define cross-service behavior that, if changed, breaks auth, retrieval quality, version/conflict discoverability, or citation UX even if the app still compiles.
>>>>>>> origin/khaled
