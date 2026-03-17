# RegTech Platform

RegTech is a local-first Jordanian legislation platform built with:

- `front_end`: Next.js 14 UI
- `nGQL`: FastAPI backend
- `postgres`: auth, RBAC, chat history, audit, and conflict cache
- `nebula-graphd`: legislation graph and retrieval store

The stack stays fully local on each developer machine. PostgreSQL and NebulaGraph are not shared unless you explicitly point them at external services.

## What Changed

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

## Wave 2 Highlights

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

Create your local env file:

```bash
cp .env.example .env
```

Important variables:

- Auth: `JWT_SECRET`, `ACCESS_TOKEN_TTL_SECONDS`, `REFRESH_TOKEN_TTL_SECONDS`
- PostgreSQL: `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`
- App DB: `DB_NAME`, `DB_USER`, `DB_PASSWORD`
- Nebula: `NEBULA_USER`, `NEBULA_PASSWORD`, `NEBULA_SPACE`
- Frontend/backend wiring: `NEXT_PUBLIC_API_URL`, `API_INTERNAL_ORIGIN`
- Bootstrap: `BOOTSTRAP_DATASET`, `BOOTSTRAP_MAX_DOCUMENTS`

## Docker Modes

### Development mode

Hot reload, source mounts, and debuggable containers:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build -d
```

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

### Frontend auth looks logged out after refresh

Check:

- backend `/api/v1/auth/refresh` returns `200`
- the refresh cookie is present
- `JWT_SECRET` is set consistently in `.env`

## More Detail

See:

- [`docs/PROJECT_DOCUMENTATION.md`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/docs/PROJECT_DOCUMENTATION.md)
- [`docs/WAVE_2_UPDATES.md`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/docs/WAVE_2_UPDATES.md)
