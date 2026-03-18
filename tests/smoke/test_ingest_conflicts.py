from __future__ import annotations

import subprocess

import httpx


def test_bootstrap_script_and_conflicts(superadmin_session: tuple[httpx.Client, str]) -> None:
    result = subprocess.run(
        ["/opt/venv/bin/python", "scripts/bootstrap_local_data.py", "--dataset", "sample", "--max-documents", "0"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "\"conflicts\"" in result.stdout

    client, _ = superadmin_session
    rebuild_response = client.post("/api/v1/conflicts/rebuild")
    assert rebuild_response.status_code == 200
    assert rebuild_response.json()["success"] is True

    conflicts_response = client.get("/api/v1/conflicts")
    assert conflicts_response.status_code == 200
    conflicts = conflicts_response.json()["conflicts"]
    assert len(conflicts) >= 1

    graph_response = client.get("/api/v1/conflicts/graph")
    assert graph_response.status_code == 200
    graph = graph_response.json()
    assert len(graph["nodes"]) >= 1
