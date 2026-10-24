"""Platform health, readiness, authentication, and browser security tests."""

import uuid

from fastapi.testclient import TestClient

from genesis.api.app import app
from genesis.api import routes
from genesis.orchestrator.executor import BuildCapacityError


def test_health_is_shallow_and_security_headers_are_present(monkeypatch):
    monkeypatch.delenv("GENESIS_API_KEYS", raising=False)
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "alive"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]


def test_readiness_checks_database(monkeypatch):
    monkeypatch.delenv("GENESIS_API_KEYS", raising=False)
    with TestClient(app) as client:
        response = client.get("/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"]["database"]["ready"] is True
    assert body["checks"]["executor"]["mode"] == "process_local"


def test_open_session_is_explicit(monkeypatch):
    monkeypatch.delenv("GENESIS_API_KEYS", raising=False)
    with TestClient(app) as client:
        response = client.get("/v1/session")

    assert response.status_code == 200
    assert response.json() == {
        "auth_enabled": False,
        "authenticated": True,
        "principal": "anonymous",
        "role": "admin",
    }


def test_authenticated_session_reports_masked_principal(monkeypatch):
    monkeypatch.setenv("GENESIS_API_KEYS", "test-api-key:user")
    with TestClient(app) as client:
        unauthorized = client.get("/v1/session")
        authorized = client.get(
            "/v1/session", headers={"X-API-Key": "test-api-key"}
        )

    assert unauthorized.status_code == 401
    assert authorized.status_code == 200
    body = authorized.json()
    assert body["auth_enabled"] is True
    assert body["authenticated"] is True
    assert body["role"] == "user"
    assert "test-api-key" not in body["principal"]


def test_capacity_rejection_marks_build_and_project_failed(monkeypatch):
    monkeypatch.delenv("GENESIS_API_KEYS", raising=False)

    def reject_build(_factory):
        raise BuildCapacityError("Build queue is full.")

    monkeypatch.setattr(routes.build_executor, "submit", reject_build)

    with TestClient(app) as client:
        project_response = client.post(
            "/v1/projects",
            json={
                "name": f"capacity-{uuid.uuid4().hex[:8]}",
                "description": "capacity rejection state",
            },
        )
        project_id = project_response.json()["id"]
        response = client.post(
            f"/v1/projects/{project_id}/build",
            json={"problem_description": "Route support requests."},
        )
        project = client.get(f"/v1/projects/{project_id}").json()
        builds = client.get(f"/v1/projects/{project_id}/builds").json()["items"]

    assert response.status_code == 429
    assert project["status"] == "failed"
    assert builds[0]["status"] == "failed"
    assert builds[0]["is_terminal"] is True
    assert builds[0]["is_running"] is False
    assert builds[0]["completed_at"] is not None
