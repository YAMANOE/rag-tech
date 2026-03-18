from __future__ import annotations

import os
import subprocess
from typing import Any

import httpx
import pytest


def _default_base_url(host_url: str, container_url: str) -> str:
    return container_url if os.path.exists("/.dockerenv") else host_url


FRONTEND_BASE_URL = os.environ.get(
    "REGTECH_FRONTEND_URL",
    _default_base_url("http://127.0.0.1:3000", "http://front_end:3000"),
)
BACKEND_BASE_URL = os.environ.get(
    "REGTECH_BACKEND_URL",
    _default_base_url("http://127.0.0.1:8001", "http://nGQL:8001"),
)


@pytest.fixture(scope="session")
def frontend_base_url() -> str:
    return FRONTEND_BASE_URL


@pytest.fixture(scope="session")
def backend_base_url() -> str:
    return BACKEND_BASE_URL


@pytest.fixture()
def web_client(backend_base_url: str) -> httpx.Client:
    with httpx.Client(base_url=backend_base_url, timeout=30.0, follow_redirects=True) as client:
        yield client


def _login(client: httpx.Client, email: str, password: str) -> dict[str, Any]:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    response.raise_for_status()
    return response.json()


def _bootstrap_dataset_if_needed(backend_base_url: str) -> None:
    with httpx.Client(base_url=backend_base_url, timeout=60.0, follow_redirects=True) as client:
        payload = _login(client, "superadmin@regtech.gov.jo", "SuperAdmin123!")
        token = str(payload["accessToken"])
        client.headers.update({"Authorization": f"Bearer {token}"})

        listing_response = client.get("/api/v1/regulations")
        if listing_response.status_code != 200:
            raise RuntimeError(f"Failed to inspect regulations before bootstrap: {listing_response.status_code}")

        listing = listing_response.json()
        if int(listing.get("total", 0)) > 0:
            return

    container_cwd = "/app/nGQL"
    local_cwd = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "nGQL"))
    bootstrap_cwd = container_cwd if os.path.exists(container_cwd) else local_cwd

    python_bin = "/opt/venv/bin/python" if os.path.exists("/opt/venv/bin/python") else "python3"
    result = subprocess.run(
        [python_bin, "scripts/bootstrap_local_data.py", "--dataset", "sample", "--max-documents", "0"],
        cwd=bootstrap_cwd,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Bootstrap failed.\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}")


@pytest.fixture(scope="session", autouse=True)
def ensure_smoke_preconditions(backend_base_url: str) -> None:
    _bootstrap_dataset_if_needed(backend_base_url)


@pytest.fixture()
def viewer_session(backend_base_url: str) -> tuple[httpx.Client, str]:
    with httpx.Client(base_url=backend_base_url, timeout=30.0, follow_redirects=True) as client:
        payload = _login(client, "viewer1@regtech.gov.jo", "Viewer12345!")
        token = str(payload["accessToken"])
        client.headers.update({"Authorization": f"Bearer {token}"})
        yield client, token


@pytest.fixture()
def admin_session(backend_base_url: str) -> tuple[httpx.Client, str]:
    with httpx.Client(base_url=backend_base_url, timeout=30.0, follow_redirects=True) as client:
        payload = _login(client, "admin1@regtech.gov.jo", "Admin12345!")
        token = str(payload["accessToken"])
        client.headers.update({"Authorization": f"Bearer {token}"})
        yield client, token


@pytest.fixture()
def superadmin_session(backend_base_url: str) -> tuple[httpx.Client, str]:
    with httpx.Client(base_url=backend_base_url, timeout=30.0, follow_redirects=True) as client:
        payload = _login(client, "superadmin@regtech.gov.jo", "SuperAdmin123!")
        token = str(payload["accessToken"])
        client.headers.update({"Authorization": f"Bearer {token}"})
        yield client, token
