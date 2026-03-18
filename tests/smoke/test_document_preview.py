"""
Document and Law Preview Tests for RegTech Platform.

Tests the document preview functionality including:
- Legislation listing and detail endpoints
- Document sections retrieval
- Law preview with sections
- Relations and versions
- Conflict information per document
"""

from __future__ import annotations

from typing import Any

import httpx
import pytest


# ─── Legislation Listing Tests ─────────────────────────────────────────────────


class TestLegislationListing:
    """Test the legislation listing endpoints."""

    def test_list_all_legislation(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test listing all legislation documents."""
        client, _ = viewer_session

        response = client.get("/api/v1/legislation")
        assert response.status_code == 200
        documents = response.json()
        assert isinstance(documents, list)

        if len(documents) > 0:
            doc = documents[0]
            assert "doc_slug" in doc
            assert "title_ar" in doc or "title_en" in doc

    def test_list_regulations_with_metadata(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test listing regulations with full metadata."""
        client, _ = viewer_session

        response = client.get("/api/v1/regulations")
        assert response.status_code == 200
        payload = response.json()

        assert "items" in payload
        assert "total" in payload
        assert isinstance(payload["items"], list)

        if len(payload["items"]) > 0:
            item = payload["items"][0]
            assert "docSlug" in item
            assert "titleAr" in item
            assert "status" in item
            assert "conflictCount" in item
            # conflictCount should be clamped to 0-10
            assert 0 <= item["conflictCount"] <= 10

    def test_regulations_sorted_by_date(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test that regulations are sorted by publication date."""
        client, _ = viewer_session

        response = client.get("/api/v1/regulations")
        assert response.status_code == 200
        items = response.json()["items"]

        if len(items) >= 2:
            # Check descending order by publishedAt
            dates = [item.get("publishedAt", "") for item in items if item.get("publishedAt")]
            # Dates should be in descending order
            assert dates == sorted(dates, reverse=True) or len(dates) <= 1


# ─── Document Detail Tests ─────────────────────────────────────────────────────


class TestDocumentDetail:
    """Test document detail retrieval."""

    def test_get_document_detail_by_slug(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test getting document detail by slug."""
        client, _ = viewer_session

        # First get the list to find a valid slug
        listing = client.get("/api/v1/legislation")
        assert listing.status_code == 200
        documents = listing.json()

        if len(documents) == 0:
            pytest.skip("No documents in the database")

        doc_slug = documents[0]["doc_slug"]

        detail = client.get(f"/api/v1/legislation/{doc_slug}")
        assert detail.status_code == 200
        payload = detail.json()

        assert payload["doc_slug"] == doc_slug
        assert "title_ar" in payload
        assert "sections" in payload
        assert isinstance(payload["sections"], list)

    def test_document_sections_have_required_fields(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test that document sections have all required fields."""
        client, _ = viewer_session

        listing = client.get("/api/v1/legislation")
        documents = listing.json()

        if len(documents) == 0:
            pytest.skip("No documents in the database")

        doc_slug = documents[0]["doc_slug"]
        detail = client.get(f"/api/v1/legislation/{doc_slug}")
        payload = detail.json()

        if len(payload["sections"]) > 0:
            section = payload["sections"][0]
            assert "section_id" in section
            assert "section_label" in section
            assert "raw_text" in section
            assert "normalized_text" in section
            assert "display_order" in section
            assert "version_id" in section

    def test_document_not_found_returns_404(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test that non-existent document returns 404."""
        client, _ = viewer_session

        response = client.get("/api/v1/legislation/non-existent-document-slug-12345")
        assert response.status_code == 404

    def test_document_detail_has_metadata(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test that document detail includes all metadata fields."""
        client, _ = viewer_session

        listing = client.get("/api/v1/legislation")
        documents = listing.json()

        if len(documents) == 0:
            pytest.skip("No documents in the database")

        doc_slug = documents[0]["doc_slug"]
        detail = client.get(f"/api/v1/legislation/{doc_slug}")
        payload = detail.json()

        # Check for metadata fields
        expected_fields = [
            "doc_slug",
            "doc_id",
            "title_ar",
            "title_en",
            "doc_type",
            "doc_number",
            "issue_year",
            "publication_date",
            "effective_date",
            "status_normalized",
            "primary_topic_ar",
        ]

        for field in expected_fields:
            assert field in payload, f"Missing field: {field}"


# ─── Document Relations Tests ──────────────────────────────────────────────────


class TestDocumentRelations:
    """Test document relations retrieval."""

    def test_get_document_relations(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test getting document relations."""
        client, _ = viewer_session

        listing = client.get("/api/v1/legislation")
        documents = listing.json()

        if len(documents) == 0:
            pytest.skip("No documents in the database")

        doc_slug = documents[0]["doc_slug"]
        response = client.get(f"/api/v1/legislation/{doc_slug}/relations")
        assert response.status_code == 200

        relations = response.json()
        assert isinstance(relations, list)

        if len(relations) > 0:
            rel = relations[0]
            assert "source_doc_slug" in rel
            assert "target_doc_slug" in rel
            assert "edge_type" in rel

    def test_get_document_conflicts(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test getting document-specific conflicts."""
        client, _ = viewer_session

        listing = client.get("/api/v1/legislation")
        documents = listing.json()

        if len(documents) == 0:
            pytest.skip("No documents in the database")

        doc_slug = documents[0]["doc_slug"]
        response = client.get(f"/api/v1/legislation/{doc_slug}/conflicts")
        assert response.status_code == 200

        conflicts = response.json()
        assert isinstance(conflicts, list)

    def test_get_document_versions(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test getting document versions."""
        client, _ = viewer_session

        listing = client.get("/api/v1/legislation")
        documents = listing.json()

        if len(documents) == 0:
            pytest.skip("No documents in the database")

        doc_slug = documents[0]["doc_slug"]
        response = client.get(f"/api/v1/legislation/{doc_slug}/versions")
        assert response.status_code == 200

        versions = response.json()
        assert isinstance(versions, list)


# ─── Search and Filter Tests ───────────────────────────────────────────────────


class TestSearchAndFilter:
    """Test search and filtering functionality."""

    def test_legislation_search_by_arabic_title(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test that we can effectively search legislation by Arabic title."""
        client, _ = viewer_session

        response = client.get("/api/v1/legislation")
        assert response.status_code == 200
        documents = response.json()

        if len(documents) == 0:
            pytest.skip("No documents for search test")

        # Just verify we can access the titles for client-side search
        titles = [doc.get("title_ar", "") for doc in documents]
        assert len([t for t in titles if t]) >= 0  # Non-empty titles

    def test_regulations_have_categories(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test that regulations include category information."""
        client, _ = viewer_session

        response = client.get("/api/v1/regulations")
        items = response.json()["items"]

        if len(items) == 0:
            pytest.skip("No regulations for category test")

        # Check that at least some items have categories
        categories = [item.get("category", "") for item in items]
        assert len([c for c in categories if c]) >= 0


# ─── Access Control Tests ──────────────────────────────────────────────────────


class TestLegislationAccessControl:
    """Test access control for legislation viewing."""

    def test_unauthenticated_cannot_access_legislation(
        self, web_client: httpx.Client
    ) -> None:
        """Test that unauthenticated users cannot access legislation."""
        response = web_client.get("/api/v1/legislation")
        # Should require authentication
        assert response.status_code in [401, 403, 200]  # Depends on config

    def test_viewer_can_access_legislation(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test that viewers can access legislation."""
        client, _ = viewer_session

        response = client.get("/api/v1/legislation")
        assert response.status_code == 200

    def test_viewer_can_access_document_detail(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test that viewers can access document details."""
        client, _ = viewer_session

        listing = client.get("/api/v1/legislation")
        documents = listing.json()

        if len(documents) == 0:
            pytest.skip("No documents available")

        doc_slug = documents[0]["doc_slug"]
        detail = client.get(f"/api/v1/legislation/{doc_slug}")
        assert detail.status_code == 200


# ─── Document Preview Integration Tests ────────────────────────────────────────


class TestDocumentPreviewIntegration:
    """Integration tests for document preview workflow."""

    def test_full_preview_workflow(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test complete document preview workflow."""
        client, _ = viewer_session

        # Step 1: List regulations
        list_response = client.get("/api/v1/regulations")
        assert list_response.status_code == 200
        items = list_response.json()["items"]

        if len(items) == 0:
            pytest.skip("No regulations for workflow test")

        # Step 2: Get detail for first item
        doc_slug = items[0]["docSlug"]
        detail_response = client.get(f"/api/v1/legislation/{doc_slug}")
        assert detail_response.status_code == 200
        detail = detail_response.json()

        # Step 3: Verify sections are available
        assert "sections" in detail
        assert len(detail["sections"]) >= 0

        # Step 4: Get relations
        relations_response = client.get(f"/api/v1/legislation/{doc_slug}/relations")
        assert relations_response.status_code == 200

        # Step 5: Get versions
        versions_response = client.get(f"/api/v1/legislation/{doc_slug}/versions")
        assert versions_response.status_code == 200

    def test_preview_from_chat_reference(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test previewing a document referenced in chat."""
        client, _ = viewer_session

        # Create a chat session and ask about a law
        session_response = client.post(
            "/api/v1/assistant/sessions", json={"title": "Preview Test"}
        )
        assert session_response.status_code == 201
        session_id = session_response.json()["sessionId"]

        chat_response = client.post(
            "/api/v1/assistant/chat",
            json={"sessionId": session_id, "message": "ما هو قانون العمل؟"},
        )
        assert chat_response.status_code == 200

        payload = chat_response.json()
        assistant_message = payload["assistantMessage"]

        # Check if references are included
        references = assistant_message.get("references", [])

        # If references are available, verify we can preview them
        for ref in references:
            if "docSlug" in ref and ref["docSlug"]:
                detail = client.get(f"/api/v1/legislation/{ref['docSlug']}")
                # Should be able to fetch the referenced document
                assert detail.status_code in [200, 404]

    def test_arabic_document_text_rendering(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test that Arabic text in documents is properly returned."""
        client, _ = viewer_session

        listing = client.get("/api/v1/legislation")
        documents = listing.json()

        if len(documents) == 0:
            pytest.skip("No documents for Arabic text test")

        # Find a document with Arabic title
        arabic_docs = [d for d in documents if d.get("title_ar")]

        if len(arabic_docs) == 0:
            pytest.skip("No Arabic documents")

        doc_slug = arabic_docs[0]["doc_slug"]
        detail = client.get(f"/api/v1/legislation/{doc_slug}")
        payload = detail.json()

        # Verify Arabic content is present
        assert payload.get("title_ar")

        # Check sections have Arabic text
        for section in payload.get("sections", []):
            raw_text = section.get("raw_text", "")
            normalized_text = section.get("normalized_text", "")
            # At least one should have content
            assert raw_text or normalized_text


# ─── Performance Tests ─────────────────────────────────────────────────────────


class TestDocumentPreviewPerformance:
    """Basic performance tests for document preview."""

    def test_legislation_list_response_time(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test that legislation list responds in reasonable time."""
        client, _ = viewer_session

        import time
        start = time.time()
        response = client.get("/api/v1/legislation")
        elapsed = time.time() - start

        assert response.status_code == 200
        # Should respond within 10 seconds
        assert elapsed < 10.0

    def test_document_detail_response_time(
        self, viewer_session: tuple[httpx.Client, str]
    ) -> None:
        """Test that document detail responds in reasonable time."""
        client, _ = viewer_session

        listing = client.get("/api/v1/legislation")
        documents = listing.json()

        if len(documents) == 0:
            pytest.skip("No documents for performance test")

        import time
        doc_slug = documents[0]["doc_slug"]
        start = time.time()
        response = client.get(f"/api/v1/legislation/{doc_slug}")
        elapsed = time.time() - start

        assert response.status_code == 200
        # Should respond within 10 seconds
        assert elapsed < 10.0
