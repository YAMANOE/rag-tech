from __future__ import annotations

from datetime import UTC, datetime

from app.embedding import repository


def test_retry_at_caps_backoff() -> None:
    retry_at = repository._retry_at(10)
    delta = retry_at - datetime.now(UTC)
    assert delta.total_seconds() <= 3600


def test_failure_status_blocks_configuration_errors() -> None:
    assert repository._failure_status("GOOGLE_API_KEY is missing.", 1) == "blocked"
    assert repository._failure_status("No embedding models are currently available.", 1) == "blocked"


def test_failure_status_uses_retry_and_failed_thresholds() -> None:
    assert repository._failure_status("timeout", 1) == "retryable"
    assert repository._failure_status("timeout", repository.settings.embedding_job_max_retries) == "failed"
