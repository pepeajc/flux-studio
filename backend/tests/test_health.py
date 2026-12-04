from typing import Literal

from fastapi.testclient import TestClient

from app import __version__
from app.core.config import Settings
from app.main import create_app


def make_client(environment: Literal["development", "production", "test"]) -> TestClient:
    settings = Settings(_env_file=None, environment=environment)  # ignore any local backend/.env
    return TestClient(create_app(settings))


def test_health_returns_ok() -> None:
    response = make_client(environment="test").get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "app_name": "Flux Studio",
        "version": __version__,
        "api_version": "v1",
        "environment": "test",
    }


def test_cors_allows_dev_origin_in_development() -> None:
    response = make_client(environment="development").get(
        "/api/v1/health", headers={"Origin": "http://localhost:5173"}
    )

    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_cors_rejects_unknown_origin() -> None:
    response = make_client(environment="development").get(
        "/api/v1/health", headers={"Origin": "http://evil.example"}
    )

    assert "access-control-allow-origin" not in response.headers


def test_cors_disabled_outside_development() -> None:
    response = make_client(environment="production").get(
        "/api/v1/health", headers={"Origin": "http://localhost:5173"}
    )

    assert "access-control-allow-origin" not in response.headers
