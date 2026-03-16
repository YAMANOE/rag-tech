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
- bootstrap and smoke scripts for reproducible local setup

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
- rebuilds and persists graph-native conflicts

The `sample` dataset lives in [`tests/fixtures/structured_seed`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/tests/fixtures/structured_seed) and is suitable for fast onboarding and smoke tests.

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
- `GET /api/v1/admin/users`
- `POST /api/v1/admin/users`
- `PATCH /api/v1/admin/users/{userId}`
- `DELETE /api/v1/admin/users/{userId}`
- `GET /api/v1/audit-logs`
- `GET /api/v1/legislation`
- `GET /api/v1/legislation/{doc_slug}`
- `GET /api/v1/regulations`
- `POST /api/v1/regulations/upload`
- `GET /api/v1/conflicts`
- `GET /api/v1/conflicts/graph`
- `POST /api/v1/conflicts/rebuild`
- `GET /api/v1/stream/logs`

The Next.js API routes still exist, but only as same-origin transport proxies.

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
- audit logging
- bootstrap and conflict rebuild
- conflict list and graph endpoints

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

See [`docs/PROJECT_DOCUMENTATION.md`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/docs/PROJECT_DOCUMENTATION.md).
