# RegTech Platform — Full Merge Reference (Exhaustive)

This document is intentionally exhaustive for codebase merging.
It consolidates implementation-level behavior across:

- `extracting_data` (scrape → parse → clean → structure)
- `nGQL` (FastAPI + LangGraph + NebulaGraph + PostgreSQL)
- `front_end` (Next.js API proxies + assistant UX + legislation viewer)
- `user_history_database` (authz/session/message/audit schema)

If two branches diverge, treat this README as the contract checklist.

---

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

---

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

---

## 5) Backend API Surface (current)

### 5.1 Health

- `GET /health` → `{ "status": "ok" }`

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

```bash
docker compose up --build
```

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

---

## 16) Known Operational Realities

- Embedding providers can hit `404` for deprecated models and `429` for quota; code handles this with fallback/retry logic.
- Strict ingestion mode intentionally fails on invalid embeddings instead of silently ingesting broken vectors.
- Backend may start even if Nebula is temporarily unavailable (schema init warning), but retrieval endpoints need Nebula reachable.

---

## 17) Seeded Accounts (fresh DB init)

- `superadmin@regtech.gov.jo` / `SuperAdmin123!`
- `admin1@regtech.gov.jo` / `Admin12345!`
- `viewer1@regtech.gov.jo` / `Viewer12345!`

---

## 18) Final Note for Your Friend (Merger)

If you can only keep one thing during merge conflict resolution, preserve contracts in sections **4 → 12** above first.
Those sections define cross-service behavior that, if changed, breaks auth, retrieval quality, version/conflict discoverability, or citation UX even if the app still compiles.
