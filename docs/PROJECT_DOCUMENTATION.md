# RegTech Platform Documentation

## 1. Purpose

RegTech is a local-first Jordanian legislation platform that combines:

- legislation extraction and structuring
- graph-backed legal retrieval in NebulaGraph
- a FastAPI application backend
- a Next.js browser UI
- PostgreSQL-backed auth, RBAC, chat history, audit, and conflict persistence

The project is intentionally designed so each developer can run the full stack locally with deterministic seed users and a reproducible bootstrap dataset.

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
| `bootstrap` | One-shot local bootstrap job | profile only |

### 2.2 Ownership Boundary

The main architectural change is ownership consolidation.

FastAPI is now the single source of truth for:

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

### 2.3 Local-First Behavior

By default, every developer has:

- a local PostgreSQL Docker volume
- a local NebulaGraph Docker volume
- local seeded users
- local ingested legislation
- local conflict cache rows

This means user accounts, uploads, and graph data do not automatically propagate across machines.

## 3. Docker and Image Model

### 3.1 Backend Image

[`nGQL/Dockerfile`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/nGQL/Dockerfile) uses:

- `base`
- `deps`
- `dev`
- `runtime`

The backend image installs Python dependencies at build time into `/opt/venv`, copies application code once, and starts directly with `uvicorn`.

### 3.2 Frontend Image

[`front_end/Dockerfile`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/front_end/Dockerfile) uses:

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

The source of truth for local configuration is [`.env.example`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/.env.example), copied to `.env`.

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

### 7.2 Ingestion

[`nGQL/app/nebula/ingest.py`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/nGQL/app/nebula/ingest.py) now:

- loads metadata needed by retrieval and conflict analysis
- tolerates missing `GOOGLE_API_KEY` by ingesting without vectors
- populates richer `Document`, `Version`, and `Section` tags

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

## 9. API Surface

### 9.1 Auth

- `POST /api/v1/auth/login`
- `POST /api/v1/auth/register`
- `POST /api/v1/auth/refresh`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/me`

### 9.2 Assistant

- `GET /api/v1/assistant/sessions`
- `POST /api/v1/assistant/sessions`
- `GET /api/v1/assistant/sessions/{sessionId}/messages`
- `DELETE /api/v1/assistant/sessions/{sessionId}`
- `POST /api/v1/assistant/chat`

### 9.3 Admin and Audit

- `GET /api/v1/admin/users`
- `POST /api/v1/admin/users`
- `PATCH /api/v1/admin/users/{userId}`
- `DELETE /api/v1/admin/users/{userId}`
- `GET /api/v1/audit-logs`

### 9.4 Legislation and Upload

- `GET /api/v1/legislation`
- `GET /api/v1/legislation/{doc_slug}`
- `GET /api/v1/regulations`
- `POST /api/v1/regulations/upload`

### 9.5 Conflicts

- `GET /api/v1/conflicts`
- `GET /api/v1/conflicts/graph`
- `POST /api/v1/conflicts/rebuild`

## 10. Local Bootstrap Strategy

### 10.1 Goal

Every developer should be able to start from:

- the same Docker topology
- the same seeded users
- the same deterministic sample legislation set
- the same bootstrap command

while still keeping all data local to their own machine.

### 10.2 Bootstrap Paths

Shell wrapper:

```bash
./scripts/bootstrap-local.sh sample
```

Python entry point:

```bash
docker compose exec -T nGQL python scripts/bootstrap_local_data.py --dataset sample --max-documents 0
```

Datasets:

- `sample`: [`tests/fixtures/structured_seed`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/tests/fixtures/structured_seed)
- `full`: [`extracting_data/data/structured`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/extracting_data/data/structured)

## 11. Smoke Testing

Smoke tests live in [`tests/smoke`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/tests/smoke).

Covered flows:

- frontend/backend startup
- auth login and `/auth/me`
- unauthorized/forbidden behavior
- regulations listing
- assistant session + chat persistence
- audit log read
- bootstrap script execution
- conflict rebuild/list/graph

Run:

```bash
./scripts/smoke-local.sh
```

## 12. Main Maintenance Entry Points

Primary files for future work:

- [`docker-compose.yml`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/docker-compose.yml)
- [`docker-compose.dev.yml`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/docker-compose.dev.yml)
- [`docker-compose.localprod.yml`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/docker-compose.localprod.yml)
- [`nGQL/app/main.py`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/nGQL/app/main.py)
- [`nGQL/app/auth/service.py`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/nGQL/app/auth/service.py)
- [`nGQL/app/db/schema_sync.py`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/nGQL/app/db/schema_sync.py)
- [`nGQL/app/conflicts/engine.py`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/nGQL/app/conflicts/engine.py)
- [`front_end/src/server/proxy.ts`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/front_end/src/server/proxy.ts)
- [`tests/smoke/conftest.py`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/tests/smoke/conftest.py)

## 13. Known Limitations

- Conflict analysis is graph-native but still rule-based; it does not yet perform deep semantic contradiction extraction across article text.
- The upload path still rebuilds conflicts at coarse granularity after ingestion.
- Local production-like mode is still a developer convenience, not a hardened internet-facing production deployment.
- NebulaGraph query robustness still depends on the local Nebula version supporting the tag and edge syntax used by schema init.
