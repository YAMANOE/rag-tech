# KA Wave vNext Integration Spec

## 1) Wave Scope And Goals

This document is the integration contract for RegTech Legal Intelligence Platform vNext.

- Backend keeps `/api/v1` stable.
- New advanced capabilities ship under `/api/v2`.
- Frontend can be rebuilt independently against this spec.
- Foundation includes shared explainability, decision traces, legal events, and temporal validity.
- First complete engine in this wave: Amendment Impact Engine.

## 2) v2 Endpoint Catalog (Request / Response)

### 2.1 Amendment Impact

`POST /api/v2/amendment-impact/analyze`

Request:

```json
{
  "source_doc_slug": "law-1966-12",
  "as_of_date": "2026-03-17",
  "max_depth": 3,
  "include_speculative": true
}
```

Response (shape):

```json
{
  "run_id": "uuid",
  "source_doc_slug": "law-1966-12",
  "summary": {
    "text": "Analyzed amendment impact...",
    "total_impacts": 9,
    "direct_impacts": 3,
    "indirect_impacts": 4,
    "speculative_impacts": 2
  },
  "impacts": [
    {
      "target_doc_slug": "law-1972-17",
      "target_section_id": null,
      "impact_type": "direct",
      "severity": "critical",
      "impact_score": 0.82,
      "confidence": 0.78,
      "affected_sectors": ["تجاري"],
      "stakeholders": ["الجهة التنظيمية"],
      "reasoning_text": "Impact inferred from ...",
      "evidence_refs": [],
      "review_recommendation": "Immediate legal review ..."
    }
  ],
  "graph": {
    "nodes": [],
    "edges": []
  },
  "confidence": {
    "overall": 0.69,
    "components": {}
  },
  "explainability": {
    "trace_id": "uuid",
    "rules_applied": [],
    "model_steps": [],
    "inference_vs_explicit": {}
  }
}
```

`GET /api/v2/amendment-impact/runs/{run_id}`

`GET /api/v2/amendment-impact/laws/{doc_slug}?limit=25`

### 2.2 Time Machine

`GET /api/v2/time-machine/laws/{doc_slug}`

`GET /api/v2/time-machine/as-of?doc_slug=law-1966-12&as_of_date=2008-05-01`

`GET /api/v2/time-machine/diff?doc_slug=law-1966-12&from_version=law-1966-12-v1&to_version=law-1966-12-v2`

### 2.3 Compliance Obligations (Commercial Pilot)

`POST /api/v2/obligations/extract`

Request:

```json
{
  "doc_slug": null,
  "max_documents": 25,
  "persist": true
}
```

`GET /api/v2/obligations?doc_slug=&sector=&status=&limit=200`

`POST /api/v2/obligations/{obligation_id}/review`

Request:

```json
{
  "decision": "approve",
  "notes": "Reviewed by legal team",
  "overrides": {}
}
```

### 2.4 Conflict Engine v2

`POST /api/v2/conflicts/analyze`

`GET /api/v2/conflicts?taxonomy=&severity=&doc_slug=&limit=200`

`GET /api/v2/conflicts/{conflict_id}/explain`

### 2.5 Drafting Assistant

`POST /api/v2/drafting/review`

Request:

```json
{
  "draft_text": "....",
  "title": "Draft Article",
  "context_doc_slug": "law-1966-12"
}
```

### 2.6 What-if Simulator

`POST /api/v2/simulations/what-if`

Request:

```json
{
  "proposal_text": "....",
  "mode": "amendment",
  "target_doc_slug": "law-1966-12",
  "include_speculative": true
}
```

## 3) Explainability Payload Contract

All advanced v2 endpoints should expose:

```json
{
  "explainability": {
    "trace_id": "uuid",
    "rules_applied": [
      { "rule": "rule_name", "params": {} }
    ],
    "model_steps": [
      { "model": "name", "purpose": "slot_fill", "status": "used|skipped" }
    ],
    "inference_vs_explicit": {
      "explicit_text_evidence": true,
      "machine_inference": true
    }
  },
  "confidence": {
    "overall": 0.0,
    "components": {}
  }
}
```

## 4) Graph Payload Contracts Per Page

### Amendment Impact Graph

```json
{
  "nodes": [
    { "id": "law-1966-12", "type": "source_law", "label": "..." , "meta": {} }
  ],
  "edges": [
    {
      "source": "law-1966-12",
      "target": "law-1972-17",
      "edge_type": "AMENDS",
      "weight": 0.81,
      "evidence_ref": {}
    }
  ]
}
```

### Time Machine Event Graph

```json
{
  "versions": [],
  "events": [
    { "event_type": "published", "event_date": "YYYY-MM-DD", "meta": {} }
  ]
}
```

### Conflict Explorer v2 Graph

Use `GET /api/v2/conflicts` rows and map:

- node id = `source_doc_slug` / `target_doc_slug`
- edge label = `conflict_taxonomy`
- edge color = severity
- tooltip = `resolution_principle + confidence`

## 5) UI Page-To-Endpoint Mapping Matrix

| Page | Primary Endpoints |
| --- | --- |
| Amendment Impact | `POST /api/v2/amendment-impact/analyze`, `GET /api/v2/amendment-impact/runs/{run_id}` |
| Time Machine | `GET /api/v2/time-machine/laws/{doc_slug}`, `GET /api/v2/time-machine/as-of`, `GET /api/v2/time-machine/diff` |
| Compliance Dashboard | `POST /api/v2/obligations/extract`, `GET /api/v2/obligations`, `POST /api/v2/obligations/{id}/review` |
| Conflict Explorer v2 | `POST /api/v2/conflicts/analyze`, `GET /api/v2/conflicts`, `GET /api/v2/conflicts/{id}/explain` |
| Drafting Assistant | `POST /api/v2/drafting/review` |
| What-if Simulator | `POST /api/v2/simulations/what-if` |

## 6) Status And Confidence Badge Rules

- Severity:
  - `critical` -> red
  - `major` -> orange
  - `minor` -> yellow
- Confidence:
  - `>= 0.75` -> high confidence
  - `0.50 - 0.74` -> medium confidence
  - `< 0.50` -> low confidence, require legal review badge
- Review recommendation badge:
  - if `review_recommendation` exists, display action chip.

## 7) Error States And Empty States

- `404`:
  - law/impact/conflict not found
- `400`:
  - invalid `as_of_date`, invalid payload
- `500`:
  - analysis or graph processing failure
- Empty state templates:
  - "No impacts detected for selected amendment scope"
  - "No obligations extracted for current pilot filter"
  - "No conflict v2 results yet; run analyze first"

## 8) Feature Flags And Rollout Sequence

Recommended frontend flags:

- `feature.v2.amendmentImpact`
- `feature.v2.timeMachine`
- `feature.v2.obligationsPilot`
- `feature.v2.conflicts`
- `feature.v2.drafting`
- `feature.v2.simulation`

Rollout order:

1. Amendment Impact + Time Machine
2. Obligations Pilot + Conflict v2
3. Drafting + What-if

## 9) Backward Compatibility Notes (v1 vs v2)

- `/api/v1/*` remains available and unchanged for legacy UI.
- `/api/v2/*` uses richer explainability and confidence payloads.
- Existing auth tokens and RBAC flow are reused.
- Existing `analysis.conflicts` remains active; v2 adds `analysis.conflict_records_v2`.

## 10) Frontend Integration Test Checklist

1. Authenticate and call each `/api/v2` endpoint with valid token.
2. Verify `explainability.trace_id` exists in all analysis endpoints.
3. Verify confidence badges render from numeric thresholds.
4. Verify graph pages can render `nodes[]` and `edges[]`.
5. Verify empty states for no-data conditions.
6. Verify low-confidence outputs surface manual review indicators.
7. Verify 4xx and 5xx errors map to user-safe UI messages.
8. Verify no regressions on existing `/api/v1` pages.

