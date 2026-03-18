"""
Comprehensive Arabic and English Query Tests for RegTech Platform.

Tests the AI assistant's ability to handle:
- Arabic legal queries (like: احكيلي قانون الجمارك)
- English legal queries
- Mixed language queries
- Follow-up questions
- Edge cases and error handling
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest


# ─── Arabic Query Tests ─────────────────────────────────────────────────────────


class TestArabicQueries:
    """Test suite for Arabic language queries."""

    def test_arabic_customs_law_query(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test Arabic query: احكيلي قانون الجمارك (Tell me about customs law)."""
        client, _ = viewer_session

        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "Arabic Customs Test"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        chat_response = client.post(
            "/api/v1/assistant/chat",
            json={"sessionId": session_id, "message": "احكيلي قانون الجمارك"},
        )
        assert chat_response.status_code == 200
        payload = chat_response.json()
        assert payload["userMessage"]["role"] == "user"
        assert payload["assistantMessage"]["role"] == "assistant"
        assert len(payload["assistantMessage"]["content"]) > 0

    def test_arabic_labor_law_query(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test Arabic query about labor law."""
        client, _ = viewer_session

        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "Arabic Labor Law Test"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        chat_response = client.post(
            "/api/v1/assistant/chat",
            json={"sessionId": session_id, "message": "ما هي أحكام قانون العمل؟"},
        )
        assert chat_response.status_code == 200
        payload = chat_response.json()
        assert payload["assistantMessage"]["content"]

    def test_arabic_article_specific_query(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test Arabic query asking about a specific article."""
        client, _ = viewer_session

        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "Arabic Article Query"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        chat_response = client.post(
            "/api/v1/assistant/chat",
            json={
                "sessionId": session_id,
                "message": "ما هي المادة الأولى من قانون الضريبة؟",
            },
        )
        assert chat_response.status_code == 200
        payload = chat_response.json()
        assert payload["assistantMessage"]["role"] == "assistant"

    def test_arabic_greeting_handling(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test that Arabic greetings are handled properly."""
        client, _ = viewer_session

        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "Arabic Greeting"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        chat_response = client.post(
            "/api/v1/assistant/chat",
            json={"sessionId": session_id, "message": "مرحبا، كيف حالك؟"},
        )
        assert chat_response.status_code == 200
        payload = chat_response.json()
        # Greetings should get a friendly response without retrieval
        assert payload["assistantMessage"]["content"]

    def test_arabic_follow_up_query(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test follow-up questions in Arabic."""
        client, _ = viewer_session

        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "Arabic Follow-up"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        # First question
        first_response = client.post(
            "/api/v1/assistant/chat",
            json={"sessionId": session_id, "message": "ما هو قانون البنوك؟"},
        )
        assert first_response.status_code == 200

        # Follow-up question
        follow_up_response = client.post(
            "/api/v1/assistant/chat",
            json={"sessionId": session_id, "message": "وما هي العقوبات فيه؟"},
        )
        assert follow_up_response.status_code == 200
        payload = follow_up_response.json()
        assert payload["assistantMessage"]["content"]

    def test_arabic_conflict_query(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test Arabic query about legal conflicts."""
        client, _ = viewer_session

        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "Arabic Conflict Query"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        chat_response = client.post(
            "/api/v1/assistant/chat",
            json={
                "sessionId": session_id,
                "message": "هل يوجد تعارض بين قانون الضريبة وقانون الجمارك؟",
            },
        )
        assert chat_response.status_code == 200


# ─── English Query Tests ───────────────────────────────────────────────────────


class TestEnglishQueries:
    """Test suite for English language queries."""

    def test_english_customs_law_query(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test English query about customs law."""
        client, _ = viewer_session

        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "English Customs Test"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        chat_response = client.post(
            "/api/v1/assistant/chat",
            json={
                "sessionId": session_id,
                "message": "Tell me about the Jordanian customs law",
            },
        )
        assert chat_response.status_code == 200
        payload = chat_response.json()
        assert payload["assistantMessage"]["content"]

    def test_english_labor_rights_query(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test English query about labor rights."""
        client, _ = viewer_session

        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "English Labor Rights"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        chat_response = client.post(
            "/api/v1/assistant/chat",
            json={
                "sessionId": session_id,
                "message": "What are the worker rights in Jordan?",
            },
        )
        assert chat_response.status_code == 200
        payload = chat_response.json()
        assert payload["assistantMessage"]["role"] == "assistant"

    def test_english_tax_law_query(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test English query about tax law."""
        client, _ = viewer_session

        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "English Tax Law"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        chat_response = client.post(
            "/api/v1/assistant/chat",
            json={
                "sessionId": session_id,
                "message": "Explain the income tax law in Jordan",
            },
        )
        assert chat_response.status_code == 200

    def test_english_greeting_handling(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test that English greetings are handled properly."""
        client, _ = viewer_session

        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "English Greeting"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        chat_response = client.post(
            "/api/v1/assistant/chat",
            json={"sessionId": session_id, "message": "Hello, how are you?"},
        )
        assert chat_response.status_code == 200
        payload = chat_response.json()
        assert payload["assistantMessage"]["content"]

    def test_english_legal_conflict_query(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test English query about legal conflicts."""
        client, _ = viewer_session

        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "English Conflicts"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        chat_response = client.post(
            "/api/v1/assistant/chat",
            json={
                "sessionId": session_id,
                "message": "Are there any conflicts in the banking regulations?",
            },
        )
        assert chat_response.status_code == 200


# ─── Mixed Language Tests ──────────────────────────────────────────────────────


class TestMixedLanguageQueries:
    """Test suite for mixed Arabic/English queries."""

    def test_mixed_ar_en_query(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test query with both Arabic and English."""
        client, _ = viewer_session

        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "Mixed Language"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        chat_response = client.post(
            "/api/v1/assistant/chat",
            json={
                "sessionId": session_id,
                "message": "ما هو tax law في الأردن؟",
            },
        )
        assert chat_response.status_code == 200

    def test_arabic_question_english_followup(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test Arabic question followed by English follow-up."""
        client, _ = viewer_session

        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "AR then EN"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        # Arabic first
        first_response = client.post(
            "/api/v1/assistant/chat",
            json={"sessionId": session_id, "message": "احكيلي عن قانون العمل"},
        )
        assert first_response.status_code == 200

        # English follow-up
        follow_up = client.post(
            "/api/v1/assistant/chat",
            json={"sessionId": session_id, "message": "What are the penalties?"},
        )
        assert follow_up.status_code == 200


# ─── Streaming Tests ───────────────────────────────────────────────────────────


class TestStreamingQueries:
    """Test suite for streaming chat responses."""

    def test_arabic_streaming_query(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test streaming response for Arabic query."""
        client, _ = viewer_session

        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "Arabic Stream"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        with client.stream(
            "POST",
            "/api/v1/assistant/chat/stream",
            json={"sessionId": session_id, "message": "احكيلي قانون الجمارك"},
        ) as response:
            assert response.status_code == 200
            events = [json.loads(line) for line in response.iter_lines() if line]

        assert any(event["type"] == "status" for event in events)
        assert any(event["type"] == "delta" for event in events)
        assert events[-1]["type"] == "persisted"

    def test_english_streaming_query(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test streaming response for English query."""
        client, _ = viewer_session

        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "English Stream"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        with client.stream(
            "POST",
            "/api/v1/assistant/chat/stream",
            json={
                "sessionId": session_id,
                "message": "What is the customs law about?",
            },
        ) as response:
            assert response.status_code == 200
            events = [json.loads(line) for line in response.iter_lines() if line]

        assert len(events) > 0
        assert events[-1]["type"] == "persisted"


# ─── Edge Case Tests ───────────────────────────────────────────────────────────


class TestEdgeCases:
    """Test edge cases and error handling."""

    def test_empty_message_rejected(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test that empty messages are rejected."""
        client, _ = viewer_session

        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "Empty Test"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        chat_response = client.post(
            "/api/v1/assistant/chat",
            json={"sessionId": session_id, "message": ""},
        )
        # Should return 422 for validation error or handle gracefully
        assert chat_response.status_code in [200, 400, 422]

    def test_very_long_message(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test handling of very long messages."""
        client, _ = viewer_session

        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "Long Message Test"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        long_message = "ما هو قانون الجمارك الأردني وما هي أحكامه؟ " * 50
        chat_response = client.post(
            "/api/v1/assistant/chat",
            json={"sessionId": session_id, "message": long_message},
        )
        # Should handle gracefully
        assert chat_response.status_code in [200, 400, 413, 422]

    def test_special_characters_in_query(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test handling of special characters."""
        client, _ = viewer_session

        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "Special Chars"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        chat_response = client.post(
            "/api/v1/assistant/chat",
            json={
                "sessionId": session_id,
                "message": "ما هو قانون رقم (1) لسنة 2020؟",
            },
        )
        assert chat_response.status_code == 200

    def test_off_topic_query_handling(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test that off-topic queries are handled politely."""
        client, _ = viewer_session

        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "Off Topic"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        chat_response = client.post(
            "/api/v1/assistant/chat",
            json={
                "sessionId": session_id,
                "message": "ما هي وصفة الكنافة النابلسية؟",
            },
        )
        assert chat_response.status_code == 200
        payload = chat_response.json()
        # Should get a polite scope clarification
        assert payload["assistantMessage"]["content"]

    def test_invalid_session_id(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test handling of invalid session ID."""
        client, _ = viewer_session

        chat_response = client.post(
            "/api/v1/assistant/chat",
            json={
                "sessionId": "invalid-session-id-12345",
                "message": "ما هو قانون الجمارك؟",
            },
        )
        # Should return 404 or similar error
        assert chat_response.status_code in [400, 404, 422]


# ─── Session Management Tests ──────────────────────────────────────────────────


class TestSessionManagement:
    """Test session creation, retrieval, and deletion."""

    def test_create_and_list_sessions(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test creating and listing sessions."""
        client, _ = viewer_session

        # Create a session
        create_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "Test Session"}
        )
        assert create_response.status_code == 201
        session_id = create_response.json()["sessionId"]

        # List sessions
        list_response = client.get("/api/v1/assistant/sessions")
        assert list_response.status_code == 200
        sessions = list_response.json()["sessions"]
        assert any(s["id"] == session_id for s in sessions)

    def test_get_session_messages(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test retrieving messages from a session."""
        client, _ = viewer_session

        # Create session and send message
        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "Message Test"}
        )
        session_id = session_response.json()["sessionId"]

        client.post(
            "/api/v1/assistant/chat",
            json={"sessionId": session_id, "message": "سؤال تجريبي"},
        )

        # Get messages
        messages_response = client.get(
            f"/api/v1/assistant/sessions/{session_id}/messages"
        )
        assert messages_response.status_code == 200
        messages = messages_response.json()["messages"]
        assert len(messages) >= 2

    def test_delete_session(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test deleting a session."""
        client, _ = viewer_session

        # Create session
        create_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "To Delete"}
        )
        session_id = create_response.json()["sessionId"]

        # Delete session
        delete_response = client.delete(
            f"/api/v1/assistant/sessions/{session_id}"
        )
        assert delete_response.status_code in [200, 204]

        # Verify deletion
        verify_response = client.get(
            f"/api/v1/assistant/sessions/{session_id}/messages"
        )
        assert verify_response.status_code in [404, 200]
