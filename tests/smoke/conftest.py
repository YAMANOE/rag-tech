from __future__ import annotations

import os
from typing import Any

import httpx
import pytest


FRONTEND_BASE_URL = os.environ.get("REGTECH_FRONTEND_URL", "http://127.0.0.1:3000")
BACKEND_BASE_URL = os.environ.get("REGTECH_BACKEND_URL", "http://127.0.0.1:8001")


@pytest.fixture(scope="session")
def frontend_base_url() -> str:
    return FRONTEND_BASE_URL


@pytest.fixture(scope="session")
def backend_base_url() -> str:
    return BACKEND_BASE_URL


@pytest.fixture()
def web_client(frontend_base_url: str) -> httpx.Client:
    with httpx.Client(base_url=frontend_base_url, timeout=30.0, follow_redirects=True) as client:
        yield client


def _login(client: httpx.Client, email: str, password: str) -> dict[str, Any]:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    response.raise_for_status()
    return response.json()


@pytest.fixture()
def viewer_session(frontend_base_url: str) -> tuple[httpx.Client, str]:
    with httpx.Client(base_url=frontend_base_url, timeout=30.0, follow_redirects=True) as client:
        payload = _login(client, "viewer1@regtech.gov.jo", "Viewer12345!")
        token = str(payload["accessToken"])
        client.headers.update({"Authorization": f"Bearer {token}"})
        yield client, token


@pytest.fixture()
def admin_session(frontend_base_url: str) -> tuple[httpx.Client, str]:
    with httpx.Client(base_url=frontend_base_url, timeout=30.0, follow_redirects=True) as client:
        payload = _login(client, "admin1@regtech.gov.jo", "Admin12345!")
        token = str(payload["accessToken"])
        client.headers.update({"Authorization": f"Bearer {token}"})
        yield client, token


@pytest.fixture()
def superadmin_session(frontend_base_url: str) -> tuple[httpx.Client, str]:
    with httpx.Client(base_url=frontend_base_url, timeout=30.0, follow_redirects=True) as client:
        payload = _login(client, "superadmin@regtech.gov.jo", "SuperAdmin123!")
        token = str(payload["accessToken"])
        client.headers.update({"Authorization": f"Bearer {token}"})
        yield client, token
