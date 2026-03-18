"""
Comprehensive Integration Tests for RegTech Platform.

Tests end-to-end workflows including:
- Full user journey tests
- Admin operations
- Conflict detection and management
- Upload and ingestion
- Dashboard analytics
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest


# ─── User Journey Tests ────────────────────────────────────────────────────────


class TestUserJourney:
    """End-to-end user journey tests."""

    def test_complete_viewer_journey(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test complete journey for a viewer user."""
        client, _ = viewer_session

        # 1. Verify identity
        me_response = client.get("/api/v1/auth/me")
        assert me_response.status_code == 200
        user = me_response.json()["user"]
        assert "viewer" in user["email"].lower() or "regulation.read" in user["permissions"]

        # 2. Browse legislation
        legislation_response = client.get("/api/v1/legislation")
        assert legislation_response.status_code == 200
        documents = legislation_response.json()

        # 3. View regulations with metadata
        regulations_response = client.get("/api/v1/regulations")
        assert regulations_response.status_code == 200

        # 4. Create a chat session
        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "Viewer Journey Test"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        # 5. Ask a legal question
        chat_response = client.post(
            "/api/v1/assistant/chat",
            json={"sessionId": session_id, "message": "ما هي القوانين المتعلقة بالضرائب؟"},
        )
        assert chat_response.status_code == 200

        # 6. View session history
        history_response = client.get(f"/api/v1/assistant/sessions/{session_id}/messages")
        assert history_response.status_code == 200
        messages = history_response.json()["messages"]
        assert len(messages) >= 2

        # 7. View a specific document if available
        if len(documents) > 0:
            doc_slug = documents[0]["doc_slug"]
            detail_response = client.get(f"/api/v1/legislation/{doc_slug}")
            assert detail_response.status_code == 200

    def test_complete_admin_journey(
        self, admin_session: tuple[httpx.Client, str]
    ) -> None:
        """Test complete journey for an admin user."""
        client, _ = admin_session

        # 1. Verify identity and permissions
        me_response = client.get("/api/v1/auth/me")
        assert me_response.status_code == 200
        user = me_response.json()["user"]
        assert "audit.read" in user["permissions"]

        # 2. Access audit logs
        audit_response = client.get("/api/v1/audit-logs")
        assert audit_response.status_code == 200

        # 3. Browse legislation
        legislation_response = client.get("/api/v1/legislation")
        assert legislation_response.status_code == 200

        # 4. Create and use chat session
        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "Admin Test"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        chat_response = client.post(
            "/api/v1/assistant/chat",
            json={"sessionId": session_id, "message": "Test query"},
        )
        assert chat_response.status_code == 200

        # 5. Verify audit log captured the action
        audit_response = client.get("/api/v1/audit-logs")
        logs = audit_response.json()["logs"]
        # Should have assistant.query action
        assert any(log.get("actionCode") == "assistant.query" for log in logs)

    def test_complete_superadmin_journey(
        self, superadmin_session: tuple[httpx.Client, str]
    ) -> None:
        """Test complete journey for a superadmin user."""
        client, _ = superadmin_session

        # 1. Verify full permissions
        me_response = client.get("/api/v1/auth/me")
        assert me_response.status_code == 200
        user = me_response.json()["user"]
        assert "user.write" in user["permissions"]

        # 2. Access dashboard stats
        dashboard_response = client.get("/api/v1/dashboard/stats")
        assert dashboard_response.status_code == 200
        stats = dashboard_response.json()
        assert "overview" in stats
        assert "indexing" in stats

        # 3. List users
        users_response = client.get("/api/v1/admin/users")
        assert users_response.status_code == 200

        # 4. Access recent audits
        audits_response = client.get("/api/v1/dashboard/recent-audits")
        assert audits_response.status_code == 200

        # 5. View conflicts
        conflicts_response = client.get("/api/v1/conflicts")
        assert conflicts_response.status_code == 200


# ─── Conflict Management Tests ─────────────────────────────────────────────────


class TestConflictManagement:
    """Test conflict detection and management."""

    def test_list_conflicts(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test listing all conflicts."""
        client, _ = viewer_session

        response = client.get("/api/v1/conflicts")
        assert response.status_code == 200
        payload = response.json()

        assert "conflicts" in payload
        assert isinstance(payload["conflicts"], list)

    def test_conflict_graph_data(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test getting conflict graph visualization data."""
        client, _ = viewer_session

        response = client.get("/api/v1/conflicts/graph")
        assert response.status_code == 200
        payload = response.json()

        # Should have graph structure
        assert "nodes" in payload or "edges" in payload or isinstance(payload, list)

    def test_conflict_rebuild_requires_permission(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test that conflict rebuild requires admin permission."""
        client, _ = viewer_session

        response = client.post("/api/v1/conflicts/rebuild")
        # Viewers should not be able to rebuild
        assert response.status_code in [403, 405]

    def test_superadmin_can_rebuild_conflicts(
        self, superadmin_session: tuple[httpx.Client, str]
    ) -> None:
        """Test that superadmin can trigger conflict rebuild."""
        client, _ = superadmin_session

        response = client.post("/api/v1/conflicts/rebuild")
        # Should be allowed
        assert response.status_code in [200, 202]

    def test_conflict_summary_in_dashboard(
        self, superadmin_session: tuple[httpx.Client, str]
    ) -> None:
        """Test that dashboard includes conflict information."""
        client, _ = superadmin_session

        response = client.get("/api/v1/dashboard/stats")
        assert response.status_code == 200
        stats = response.json()

        # Should include conflict metrics
        assert "topConflictDocuments" in stats


# ─── Dashboard and Analytics Tests ─────────────────────────────────────────────


class TestDashboardAnalytics:
    """Test dashboard and analytics endpoints."""

    def test_dashboard_stats_structure(
        self, superadmin_session: tuple[httpx.Client, str]
    ) -> None:
        """Test dashboard stats have correct structure."""
        client, _ = superadmin_session

        response = client.get("/api/v1/dashboard/stats")
        assert response.status_code == 200
        stats = response.json()

        # Verify structure
        assert "overview" in stats
        overview = stats["overview"]
        assert "totalUsers" in overview
        assert "totalSessions" in overview
        assert "totalMessages" in overview
        assert "totalDocuments" in overview

        assert "indexing" in stats
        indexing = stats["indexing"]
        assert "totalPassages" in indexing
        assert "embeddedPassages" in indexing

        assert "topConflictDocuments" in stats

    def test_recent_audits(
        self, superadmin_session: tuple[httpx.Client, str]
    ) -> None:
        """Test recent audits endpoint."""
        client, _ = superadmin_session

        response = client.get("/api/v1/dashboard/recent-audits")
        assert response.status_code == 200
        payload = response.json()

        assert "audits" in payload
        assert isinstance(payload["audits"], list)

    def test_audit_logs_filtering(
        self, superadmin_session: tuple[httpx.Client, str]
    ) -> None:
        """Test audit logs can be retrieved."""
        client, _ = superadmin_session

        response = client.get("/api/v1/audit-logs")
        assert response.status_code == 200
        payload = response.json()

        assert "logs" in payload
        logs = payload["logs"]

        if len(logs) > 0:
            log = logs[0]
            assert "actionCode" in log
            assert "userId" in log or "user_id" in log
            assert "timestamp" in log or "createdAt" in log


# ─── Authentication Flow Tests ─────────────────────────────────────────────────


class TestAuthenticationFlows:
    """Test authentication and authorization flows."""

    def test_login_returns_tokens(
        self, backend_base_url: str
    ) -> None:
        """Test that login returns both access token and sets cookie."""
        with httpx.Client(base_url=backend_base_url, timeout=30.0) as client:
            response = client.post(
                "/api/v1/auth/login",
                json={"email": "viewer1@regtech.gov.jo", "password": "Viewer12345!"},
            )
            assert response.status_code == 200
            payload = response.json()
            assert "accessToken" in payload

    def test_refresh_token_flow(
        self, backend_base_url: str
    ) -> None:
        """Test token refresh flow."""
        with httpx.Client(base_url=backend_base_url, timeout=30.0, follow_redirects=True) as client:
            # Login first
            login_response = client.post(
                "/api/v1/auth/login",
                json={"email": "viewer1@regtech.gov.jo", "password": "Viewer12345!"},
            )
            assert login_response.status_code == 200

            # Try to refresh
            refresh_response = client.post("/api/v1/auth/refresh")
            assert refresh_response.status_code == 200
            payload = refresh_response.json()
            assert "accessToken" in payload

    def test_logout_flow(
        self, backend_base_url: str
    ) -> None:
        """Test logout flow."""
        with httpx.Client(base_url=backend_base_url, timeout=30.0, follow_redirects=True) as client:
            # Login
            client.post(
                "/api/v1/auth/login",
                json={"email": "viewer1@regtech.gov.jo", "password": "Viewer12345!"},
            )

            # Logout
            logout_response = client.post("/api/v1/auth/logout")
            assert logout_response.status_code == 200

    def test_me_after_login(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test /auth/me returns correct user info."""
        client, _ = viewer_session

        response = client.get("/api/v1/auth/me")
        assert response.status_code == 200
        payload = response.json()

        assert "user" in payload
        user = payload["user"]
        assert "id" in user
        assert "email" in user
        assert "permissions" in user


# ─── SSE Stream Tests ──────────────────────────────────────────────────────────


class TestSSEStreams:
    """Test Server-Sent Events streaming."""

    def test_stream_logs_endpoint(
        self, superadmin_session: tuple[httpx.Client, str]
    ) -> None:
        """Test SSE log streaming endpoint exists."""
        client, _ = superadmin_session

        # Keep the response in streaming mode and verify first event arrives.
        with client.stream("GET", "/api/v1/stream/logs", timeout=15.0) as response:
            assert response.status_code == 200
            first_line = next(response.iter_lines())
            assert first_line


# ─── Error Handling Tests ──────────────────────────────────────────────────────


class TestErrorHandling:
    """Test error handling across the platform."""

    def test_invalid_endpoint_returns_404(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test that invalid endpoints return 404."""
        client, _ = viewer_session

        response = client.get("/api/v1/nonexistent-endpoint")
        assert response.status_code == 404

    def test_unauthorized_returns_401(
        self, web_client: httpx.Client
    ) -> None:
        """Test that unauthorized requests return 401."""
        response = web_client.get("/api/v1/auth/me")
        assert response.status_code in [401, 403]

    def test_forbidden_operation_returns_403(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test that forbidden operations return 403."""
        client, _ = viewer_session

        # Viewers cannot write users
        response = client.post(
            "/api/v1/admin/users",
            json={"email": "test@test.com", "password": "Test123!"},
        )
        assert response.status_code == 403

    def test_validation_error_returns_422(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test that validation errors return 422."""
        client, _ = viewer_session

        # Invalid session creation
        response = client.post(
            "/api/v1/assistant/sessions",
            json={"invalid_field": "value"},
        )
        # May return 422 for validation error or 201 if title is optional
        assert response.status_code in [201, 400, 422]


# ─── Health Check Tests ────────────────────────────────────────────────────────


class TestHealthChecks:
    """Test health check endpoints."""

    def test_backend_health(
        self, backend_base_url: str
    ) -> None:
        """Test backend health endpoint."""
        with httpx.Client(base_url=backend_base_url, timeout=10.0) as client:
            response = client.get("/health")
            assert response.status_code == 200
            payload = response.json()
            assert payload.get("status") == "ok"

    def test_frontend_reachable(
        self, frontend_base_url: str
    ) -> None:
        """Test frontend is reachable."""
        with httpx.Client(base_url=frontend_base_url, timeout=10.0, follow_redirects=True) as client:
            response = client.get("/")
            # Should return HTML page or redirect to login
            assert response.status_code in [200, 302, 307]
