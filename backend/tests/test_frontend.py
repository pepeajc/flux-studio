from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_settings

INDEX = "<!doctype html><div id=app></div>"


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    """A minimal Vite build: index.html, a hashed asset and a public file."""
    root = tmp_path / "dist"
    (root / "assets").mkdir(parents=True)
    (root / "index.html").write_text(INDEX)
    (root / "assets" / "index-abc123.js").write_text("console.log('app')")
    (root / "favicon.ico").write_bytes(b"\x00\x01")
    (tmp_path / "secret.txt").write_text("outside dist")
    return root


@pytest.fixture
def web(tmp_path: Path, dist: Path) -> Iterator[TestClient]:
    settings = make_settings(tmp_path / "storage", serve_frontend=True, frontend_dist_dir=dist)
    with TestClient(create_app(settings)) as client:
        yield client


def test_root_serves_the_app_without_caching_it(web: TestClient) -> None:
    response = web.get("/")

    assert response.status_code == 200
    assert response.text == INDEX
    assert response.headers["cache-control"] == "no-cache"


def test_client_routes_fall_back_to_index(web: TestClient) -> None:
    for path in ("/history", "/lora/datasets/abc", "/settings"):
        response = web.get(path)
        assert response.status_code == 200
        assert response.text == INDEX


def test_hashed_assets_are_cached_forever(web: TestClient) -> None:
    response = web.get("/assets/index-abc123.js")

    assert response.status_code == 200
    assert "console.log" in response.text
    assert "immutable" in response.headers["cache-control"]


def test_public_files_are_served_without_long_cache(web: TestClient) -> None:
    response = web.get("/favicon.ico")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-cache"


def test_the_api_still_answers(web: TestClient) -> None:
    assert web.get("/api/v1/health").json()["status"] == "ok"


def test_unknown_api_paths_stay_json_404(web: TestClient) -> None:
    for path in ("/api/v1/nope", "/api/nope", "/api"):
        response = web.get(path)
        assert response.status_code == 404
        assert response.json()["error"]["kind"] == "not_found"


def test_paths_outside_dist_are_never_served(web: TestClient) -> None:
    for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/..%2f..%2fsecret.txt"):
        response = web.get(path)
        assert "outside dist" not in response.text


def test_the_frontend_is_not_in_the_openapi_schema(web: TestClient) -> None:
    paths = web.get("/openapi.json").json()["paths"]

    assert all(path.startswith("/api/") for path in paths)


def test_a_missing_build_fails_at_startup_with_a_clear_message(tmp_path: Path) -> None:
    settings = make_settings(
        tmp_path / "storage", serve_frontend=True, frontend_dist_dir=tmp_path / "nothing"
    )

    with pytest.raises(RuntimeError, match="make start"):
        create_app(settings)


def test_frontend_is_not_served_by_default(client: TestClient) -> None:
    assert client.get("/").status_code == 404
