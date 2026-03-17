from __future__ import annotations

import json

import httpx


def test_chat_flow_and_session_history(
    viewer_session: tuple[httpx.Client, str],
    superadmin_session: tuple[httpx.Client, str],
) -> None:
    viewer_client, _ = viewer_session
    superadmin_client, _ = superadmin_session

    session_response = viewer_client.post("/api/v1/assistant/sessions", json={"title": "Smoke session"})
    assert session_response.status_code == 201
    session_id = session_response.json()["sessionId"]

    chat_response = viewer_client.post(
        "/api/v1/assistant/chat",
        json={"sessionId": session_id, "message": "ما هو موضوع هذا القانون؟"},
    )
    assert chat_response.status_code == 200
    payload = chat_response.json()
    assert payload["userMessage"]["role"] == "user"
    assert payload["assistantMessage"]["role"] == "assistant"

    history_response = viewer_client.get(f"/api/v1/assistant/sessions/{session_id}/messages")
    assert history_response.status_code == 200
    history = history_response.json()["messages"]
    assert len(history) >= 2

    audit_response = superadmin_client.get("/api/v1/audit-logs")
    assert audit_response.status_code == 200
    logs = audit_response.json()["logs"]
    assert any(log["actionCode"] == "assistant.query" for log in logs)


def test_chat_stream_flow_returns_persisted_messages(
    viewer_session: tuple[httpx.Client, str],
) -> None:
    viewer_client, _ = viewer_session

    session_response = viewer_client.post("/api/v1/assistant/sessions", json={"title": "Stream session"})
    assert session_response.status_code == 201
    session_id = session_response.json()["sessionId"]

    with viewer_client.stream(
        "POST",
        "/api/v1/assistant/chat/stream",
        json={"sessionId": session_id, "message": "مرحبا"},
    ) as response:
        assert response.status_code == 200
        events = [
            json.loads(line)
            for line in response.iter_lines()
            if line
        ]

    assert any(event["type"] == "status" for event in events)
    assert any(event["type"] == "delta" for event in events)
    assert events[-1]["type"] == "persisted"
    assert events[-1]["assistantMessage"]["role"] == "assistant"


def test_legislation_detail_includes_full_law_section_fields(
    viewer_session: tuple[httpx.Client, str],
) -> None:
    viewer_client, _ = viewer_session

    listing = viewer_client.get("/api/v1/legislation")
    assert listing.status_code == 200
    documents = listing.json()
    assert len(documents) >= 1

    doc_slug = documents[0]["doc_slug"]
    detail = viewer_client.get(f"/api/v1/legislation/{doc_slug}")
    assert detail.status_code == 200
    payload = detail.json()
    assert len(payload["sections"]) >= 1
    assert "raw_text" in payload["sections"][0]
    assert "display_order" in payload["sections"][0]
