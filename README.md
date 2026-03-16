# RegTech Systems

This workspace now contains four connected systems:

- `extracting_data`: automated LOB extraction/cleaning/structuring pipeline (JSON outputs)
- `front_end`: Next.js GUI (sign in/sign up, super admin/admin/viewer portals, assistant chat)
- `user_history_database`: Dockerized PostgreSQL for users, roles, permissions, audit logs, and chat history
- `nGQL`: FastAPI backend that bridges PostgreSQL + NebulaGraph + LangGraph agent (Gemini Flash)

## 1) Prerequisites

- Docker Desktop (running)
- Node.js 18+ and npm
- (Optional) Python venv if you later use `requirements.txt`

## 2) Single Configuration File

Use only the root `.env` file at:

- `.env`

It contains Docker PostgreSQL, frontend API, auth token, and DB connection settings.

## 3) Start Infrastructure (Single Docker Compose)

From workspace root:

```bash
docker compose up -d
docker compose ps
```

Expected:

- container `regtech-postgres` is `Up`
- health status becomes `healthy`

Useful checks:

```bash
docker compose logs -f postgres
docker compose exec -T postgres psql -U regtech_admin -d regtech_authz -c "SELECT NOW();"
docker compose exec -T postgres psql -U regtech_admin -d regtech_authz -c "SELECT COUNT(*) FROM authz.users;"
docker compose exec -T postgres psql -U regtech_admin -d regtech_authz -c "SELECT COUNT(*) FROM authz.chat_sessions;"
```

You can also start a subset:

```bash
docker compose up -d postgres
docker compose up -d nebula-metad nebula-storaged nebula-graphd
```

## 4) Run NebulaGraph (Local)

Graph endpoint expected by backend: `127.0.0.1:9669`

## 5) Run nGQL FastAPI Backend

From workspace root:

```bash
# install requirements manually when ready
# pip install -r requirements.txt

cd nGQL
uvicorn app.main:app --reload --port 8001
```

Health check:

```bash
curl http://127.0.0.1:8001/health
```

## 5.1) Extract JSON and Ingest into Graph

Run extraction (JSON is always written; CSV export is opt-in):

```bash
cd extracting_data
python scripts/run_pipeline.py --slug legislation-3452 --url "https://www.lob.gov.jo/?v=2&lang=ar#!/LegislationDetails?LegislationID=3452&LegislationType=2&isMod=false"
```

Structured JSON output is under `extracting_data/data/structured/`.

Load structured JSON into NebulaGraph:

```bash
cd nGQL
python ingest_structured_data.py
```

Chat contract endpoint:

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

## 6) Run GUI

From workspace root:

```bash
cd front_end
npm install
npm run dev
```

Open `http://localhost:3000`.

Assistant chat route in GUI now calls `NQGL_CHAT_API_URL` (default `http://127.0.0.1:8001/api/v1/chat`).

## 7) Quick Functional Test (DB + GUI link)

1. Open `/signup` and create a new user (viewer)
2. Open `/login` and log in with that new user
3. Open `/assistant`, create/send messages
4. Refresh browser page
5. Confirm previous conversation is still present

DB verification:

```bash
docker compose exec -T postgres psql -U regtech_admin -d regtech_authz -c "SELECT chat_session_id, user_id, message_count, last_activity_at FROM authz.chat_sessions ORDER BY last_activity_at DESC LIMIT 5;"
docker compose exec -T postgres psql -U regtech_admin -d regtech_authz -c "SELECT chat_session_id, message_role, LEFT(message_text, 80), created_at FROM authz.chat_messages ORDER BY created_at DESC LIMIT 10;"
```

## 8) Seeded Accounts (after fresh DB init)

- Super Admin: `superadmin@regtech.gov.jo` / `SuperAdmin123!`
- Admin: `admin1@regtech.gov.jo` / `Admin12345!`
- Viewer: `viewer1@regtech.gov.jo` / `Viewer12345!`

Super admin can create admin/viewer accounts from the admin management portal.

## 9) Reset Database (if needed)

```bash
docker compose down -v
docker compose up -d
```

This recreates the database and re-runs SQL init scripts.
