# Wave 2 Updates

## Scope

Wave 2 is the second major hardening pass on the local-first RegTech platform. It focuses on the assistant runtime, chat UX, analytics, real-data cleanup, and deeper automated validation.

Validated on March 16, 2026:

- full test suite result: `135 passed`

## Shipped Changes

### 1. Self-RAG Assistant Pipeline

The assistant is now organized into dedicated modules:

- [`nGQL/app/agent/guardrails.py`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/nGQL/app/agent/guardrails.py)
- [`nGQL/app/agent/memory.py`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/nGQL/app/agent/memory.py)
- [`nGQL/app/agent/suggestions.py`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/nGQL/app/agent/suggestions.py)
- [`nGQL/app/agent/pipeline.py`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/nGQL/app/agent/pipeline.py)
- [`nGQL/app/agent/schemas.py`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/nGQL/app/agent/schemas.py)

The runtime flow is:

1. classify the input quickly
2. allow greetings directly
3. reject clearly unrelated questions politely
4. retrieve legal evidence in parallel from vector and graph paths
5. synthesize a grounded medium-length answer
6. add output guardrails and suggestions
7. persist memory and response metadata

### 2. Faster Guardrails Without Slowing the Assistant

Wave 2 guardrails were designed to be lightweight:

- greeting and off-topic detection are heuristic and fast
- follow-up detection reuses session memory instead of running extra LLM calls
- medium-answer enforcement is string-level post-processing
- insufficient-context handling is deterministic and immediate

This keeps the assistant practical for local deployment while still adding clear boundaries.

### 3. Streaming Chat

New endpoint:

- `POST /api/v1/assistant/chat/stream`

Streaming is NDJSON-based and emits:

- `status`
- `delta`
- `done`
- `persisted`

Behavior:

- the UI sees an early stream event quickly
- if token streaming is available, deltas arrive incrementally
- if token streaming is not available, the backend falls back to block streaming so the response still appears early

### 4. Session Memory

Each chat session now stores compact memory in PostgreSQL and reuses it for follow-up questions.

Persisted items include:

- recent questions
- recent answers
- recent document slugs
- recent topics
- last answer summary
- retrieval count

This improves multi-turn continuity without storing a heavy full-agent state object.

### 5. Suggestions and Better Chat UX

Assistant responses can now carry suggestion chips such as:

- summary
- full text
- follow-up clarification
- conflict check

Frontend chat improvements include:

- stream status badges
- persisted suggestions on history reload
- suggestion-triggered follow-up prompts
- legislation side panel integration for full-text navigation

Main UI file:

- [`front_end/src/app/(platform)/assistant/page.tsx`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/front_end/src/app/(platform)/assistant/page.tsx)

### 6. Conflict Count Normalization

Wave 2 enforces the UI rule that displayed regulation conflict counts stay between `0` and `10`.

Implementation:

- regulation list count is clamped for display
- analytics keeps both a clamped score and the raw total

Relevant files:

- [`nGQL/app/agent/guardrails.py`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/nGQL/app/agent/guardrails.py)
- [`nGQL/app/api/legislation.py`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/nGQL/app/api/legislation.py)
- [`nGQL/app/api/dashboard.py`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/nGQL/app/api/dashboard.py)

### 7. Real Admin Analytics Dashboard

The admin landing page is now backed by live PostgreSQL and NebulaGraph data instead of placeholders.

Added backend endpoints:

- `GET /api/v1/dashboard/stats`
- `GET /api/v1/dashboard/recent-audits`

The dashboard now shows:

- regulation totals
- user and session counts
- open and resolved conflicts
- average assistant latency
- role breakdown
- conflict severity breakdown
- assistant query volume
- top conflict documents
- recent audit activity

Frontend entry point:

- [`front_end/src/app/(platform)/admin/page.tsx`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/front_end/src/app/(platform)/admin/page.tsx)

### 8. Audit and Log Page Improvements

The audit page now includes:

- real summary cards
- real average assistant latency
- real open conflict totals
- the existing live SSE log stream

Frontend entry point:

- [`front_end/src/app/(platform)/admin/audit-logs/page.tsx`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/front_end/src/app/(platform)/admin/audit-logs/page.tsx)

### 9. Mock Data Cleanup

Wave 2 removed remaining fake frontend data sources that were still affecting runtime behavior.

Removed:

- [`front_end/src/lib/mock-data.ts`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/front_end/src/lib/mock-data.ts)
- seeded notification items from [`front_end/src/lib/notificationStore.ts`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/front_end/src/lib/notificationStore.ts)
- fake upload conflict simulation from [`front_end/src/app/(platform)/legislation/upload/page.tsx`](/Users/karambalasmeh/9XAI/reg_tech/Reg-Tech/Code/front_end/src/app/(platform)/legislation/upload/page.tsx)

The upload page now reports real backend-driven results instead of simulated conflict outcomes.

### 10. Async and Scale-Oriented Backend Behavior

Wave 2 leans harder into async behavior:

- FastAPI endpoints stay async
- retrieval paths run concurrently
- streaming responses avoid waiting for a single final payload
- persistence happens after final stream output is assembled

This does not make the system horizontally distributed, but it is a cleaner base for handling more simultaneous users on a local or modest shared deployment.

### 11. Testing Expansion

Wave 2 added extensive unit and smoke coverage, including:

- guardrails
- memory handling
- suggestion generation
- token and auth service logic
- self-RAG pipeline behavior
- streaming path coverage
- conflict engine rules
- dashboard and streaming smoke coverage

Run the full suite:

```bash
./scripts/test-local.sh
```

Run smoke only:

```bash
./scripts/smoke-local.sh
```

## Current Operational Notes

- The assistant now behaves better on greetings and unrelated prompts.
- Streaming is available end-to-end.
- The admin analytics page and audit page are real.
- Conflict counts respect the `0..10` UI requirement.
- Session memory is persisted.
- The system still remains fully local-first.

## Known Remaining Limits

- Conflict analysis is still rule-based, not deep semantic contradiction analysis.
- Token streaming depends on model/runtime support; otherwise block streaming is used.
- Embedding availability depends on the configured Gemini embedding model and credentials.
