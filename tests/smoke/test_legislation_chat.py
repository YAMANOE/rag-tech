from __future__ import annotations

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
