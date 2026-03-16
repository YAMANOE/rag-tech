# RegTech Platform (Jordanian Legislation Intelligence)

An end-to-end platform for Jordanian legislation processing and legal-assistant chat.

The project combines four subsystems:

- `extracting_data` — scraping, parsing, cleaning, structuring, validating, and exporting legal documents from `lob.gov.jo`.
- `nGQL` — FastAPI backend (chat + legislation APIs + upload + streaming logs) connected to PostgreSQL and NebulaGraph.
- `front_end` — Next.js web application for authentication, dashboards, legislation views, and assistant chat.
- `user_history_database` — PostgreSQL schema/seed setup for users, roles, permissions, sessions, messages, and audits.

---

## Table of Contents

1. [Architecture](#architecture)
2. [Repository Structure](#repository-structure)
3. [Prerequisites](#prerequisites)
4. [Configuration](#configuration)
5. [Run Everything with Docker Compose](#run-everything-with-docker-compose)
6. [Data Pipeline + Graph Ingestion](#data-pipeline--graph-ingestion)
7. [Run Locally (without Docker for app services)](#run-locally-without-docker-for-app-services)
8. [Main API Endpoints](#main-api-endpoints)
9. [Validation & Testing](#validation--testing)
10. [Troubleshooting](#troubleshooting)
11. [Operational Notes](#operational-notes)

---

## Architecture

High-level flow:

1. `extracting_data` produces structured legal JSON.
2. `nGQL/ingest_structured_data.py` loads structured output into NebulaGraph.
3. `front_end` handles user-facing workflows (auth, admin, regulations, assistant UX).
4. `front_end` sends assistant requests to `nGQL` chat API.
5. `nGQL` retrieves legal context from NebulaGraph and persists chat history/audits in PostgreSQL.

Core infrastructure/services:

- PostgreSQL (authz, users, chat history, audits)
- NebulaGraph (`metad`, `storaged`, `graphd`)
- FastAPI (`nGQL`, port `8001`)
- Next.js (`front_end`, port `3000`)

---

## Repository Structure

```text
.
├── docker-compose.yml
├── README.md
├── requirements.txt
├── extracting_data/
│   ├── ARCHITECTURE.md
│   ├── config/
│   ├── data/
│   ├── models/
│   ├── pipeline/
│   ├── scripts/
│   ├── tests/
│   └── utils/
├── nGQL/
│   ├── app/
│   ├── ingest_structured_data.py
│   └── init_nebula_schema.py
├── front_end/
│   ├── package.json
│   └── src/
└── user_history_database/
		└── database/
```

---

## Prerequisites

- Docker Desktop (running)
- Docker Compose v2

Optional for local (non-compose) app runs:

- Python `3.11+`
- Node.js `20+`

---

## Configuration

Use the root `.env` file at project root.

Important variables:

- DB: `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`
- Postgres container settings: `POSTGRES_*`
- Backend LLM: `GOOGLE_API_KEY`, `GEMINI_MODEL`
- Nebula: `NEBULA_HOST`, `NEBULA_PORT`, `NEBULA_USER`, `NEBULA_PASSWORD`, `NEBULA_SPACE`
- Frontend chat target: `NQGL_CHAT_API_URL`

In Docker Compose, service hostnames are automatically corrected to internal DNS names:

- `DB_HOST=postgres`
- `NEBULA_HOST=nebula-graphd`
- `NQGL_CHAT_API_URL=http://nGQL:8001/api/v1/chat`

---

## Run Everything with Docker Compose

From project root:

```bash
docker compose up --build
```

This starts:

- `postgres`
- `nebula-metad`
- `nebula-storaged`
- `nebula-graphd`
- `nGQL` (FastAPI on `8001`)
- `front_end` (Next.js dev server on `3000`)

Check status:

```bash
docker compose ps
```

Access:

- Frontend: `http://localhost:3000`
- Backend health: `http://localhost:8001/health`

Follow logs:

```bash
docker compose logs -f nGQL
docker compose logs -f front_end
docker compose logs -f postgres
```

Stop stack:

```bash
docker compose down
```

Reset DB volumes:

```bash
docker compose down -v
docker compose up --build
```

---

## Data Pipeline + Graph Ingestion

### 1) Run extraction pipeline

Example single document:

```bash
cd extracting_data
python scripts/run_pipeline.py \
	--slug legislation-3452 \
	--url "https://www.lob.gov.jo/?v=2&lang=ar#!/LegislationDetails?LegislationID=3452&LegislationType=2&isMod=false"
```

Structured output location:

- `extracting_data/data/structured/`

### 2) Ingest into NebulaGraph

From root (or `nGQL` folder):

```bash
cd nGQL
python ingest_structured_data.py --max-documents 0
```

`--max-documents 0` means ingest all available documents.

> Note: if `extracting_data/data/structured/docs/` is empty, ingestion falls back to summaries. This allows basic retrieval but with less rich context.

---

## Run Locally (without Docker for app services)

If you want app services on your host while DBs stay in Docker:

### Backend

```bash
pip install -r requirements.txt
cd nGQL
uvicorn app.main:app --reload --host 0.0.0.0 --port 8001
```

### Frontend

```bash
cd front_end
npm install
npm run dev -- --hostname 0.0.0.0 --port 3000
```

---

## Main API Endpoints

From `nGQL`:

- `GET /health` — service health
- `POST /api/v1/chat` — legal assistant chat
- `GET /api/v1/legislation` — list laws from graph
- `GET /api/v1/legislation/{doc_slug}` — law details + sections
- `POST /api/v1/regulations/upload` — upload PDF/JSON and process
- `GET /api/v1/stream/logs` — SSE stream for app + audit logs

Example chat request:

```bash
curl -X POST http://127.0.0.1:8001/api/v1/chat \
	-H "Content-Type: application/json" \
	-d '{
		"user_id": "00000000-0000-0000-0000-000000000000",
		"session_id": "11111111-1111-1111-1111-111111111111",
		"message": "ما هي المتطلبات الأساسية؟",
		"history": []
	}'
```

---

## Validation & Testing

### Extraction tests

```bash
python -m pytest extracting_data/tests -q
```

### Compose validation

```bash
docker compose config
```

### Quick functional smoke

1. Open `http://localhost:3000`
2. Login using seeded account
3. Open assistant page and send a message
4. Confirm chat session/messages persist after refresh

---

## Troubleshooting

### Assistant replies with "لا تتوفر بيانات كافية في قاعدة المعرفة"

Check in order:

1. Ingestion completed (`python ingest_structured_data.py --max-documents 0`).
2. Nebula services are up (`docker compose ps`).
3. Backend can reach Nebula (`NEBULA_HOST`, `NEBULA_PORT`, credentials in `.env`).
4. `GOOGLE_API_KEY` is valid and not quota-exhausted.

### Frontend cannot reach backend

- In Docker: use `NQGL_CHAT_API_URL=http://nGQL:8001/api/v1/chat`.
- On host: use `http://127.0.0.1:8001/api/v1/chat`.

### Backend startup fails on config imports

- Ensure `requirements.txt` installed (includes `pydantic-settings`).

### Slow compose startup

- Current compose installs dependencies on container startup (`pip install`, `npm ci`).
- For faster boot, replace runtime install with dedicated Dockerfiles/images.

---

## Operational Notes

- The root compose is configured for development mode (hot reload enabled for backend/frontend).
- `nGQL` initializes Nebula schema on startup and continues if Nebula is temporarily unavailable.
- Extraction pipeline architecture details are documented in `extracting_data/ARCHITECTURE.md`.

---

## Seeded Accounts (fresh PostgreSQL init)

- Super Admin: `superadmin@regtech.gov.jo` / `SuperAdmin123!`
- Admin: `admin1@regtech.gov.jo` / `Admin12345!`
- Viewer: `viewer1@regtech.gov.jo` / `Viewer12345!`

