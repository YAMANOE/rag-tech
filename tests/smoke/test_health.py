from __future__ import annotations

import httpx


def test_health(frontend_base_url: str, backend_base_url: str) -> None:
    frontend = httpx.get(f"{frontend_base_url}/login", timeout=30.0)
    backend = httpx.get(f"{backend_base_url}/health", timeout=30.0)

    assert frontend.status_code == 200
    assert backend.status_code == 200
    assert backend.json()["status"] == "ok"


def test_regulations_are_available(viewer_session: tuple[httpx.Client, str]) -> None:
    client, _ = viewer_session
    response = client.get("/api/v1/regulations")
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] >= 1
    assert len(payload["items"]) >= 1
