from __future__ import annotations

import httpx


def test_login_and_me(superadmin_session: tuple[httpx.Client, str]) -> None:
    client, _ = superadmin_session
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 200
    payload = response.json()["user"]
    assert payload["email"] == "superadmin@regtech.gov.jo"
    assert "user.write" in payload["permissions"]


def test_viewer_cannot_read_audit(viewer_session: tuple[httpx.Client, str]) -> None:
    client, _ = viewer_session
    response = client.get("/api/v1/audit-logs")
    assert response.status_code == 403


def test_invalid_token_is_rejected(web_client: httpx.Client) -> None:
    response = web_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer invalid-token"},
    )
    assert response.status_code == 401


def test_admin_dashboard_stats_are_available(superadmin_session: tuple[httpx.Client, str]) -> None:
    client, _ = superadmin_session
    response = client.get("/api/v1/dashboard/stats")
    assert response.status_code == 200
    payload = response.json()
    assert payload["overview"]["totalUsers"] >= 1
    assert "topConflictDocuments" in payload
    assert "indexing" in payload
    assert payload["indexing"]["totalPassages"] >= payload["indexing"]["embeddedPassages"]
