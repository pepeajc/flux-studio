"""Pronósticos: catalog, logo serving and on-demand Pillow rendering of matchups."""

import io
from pathlib import Path
from typing import cast

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import create_app
from app.services.pronosticos.renderer import ASPECT_SIZES
from tests.conftest import make_settings


def _write_logo(path: Path, color: tuple[int, int, int] = (200, 40, 40)) -> None:
    Image.new("RGBA", (64, 64), (*color, 255)).save(path)


def _client(
    tmp_path: Path, logos: tuple[str, ...] = ("boston-celtics", "los-angeles-lakers")
) -> TestClient:
    logos_dir = tmp_path / "pronostico_logos"
    logos_dir.mkdir()
    for slug in logos:
        _write_logo(logos_dir / f"{slug}.png")
    settings = make_settings(tmp_path / "storage", pronostico_logos_dir=logos_dir)
    return TestClient(create_app(settings))


def test_teams_lists_every_team_with_formats_and_logo_state(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.get("/api/v1/pronosticos/teams")

    assert response.status_code == 200
    body = response.json()
    assert [aspect["id"] for aspect in body["aspects"]] == list(ASPECT_SIZES)
    assert [split["id"] for split in body["splits"]] == ["diagonal", "zigzag", "wave"]
    by_slug = {team["slug"]: team for team in body["teams"]}
    assert len(by_slug) == 30
    assert by_slug["los-angeles-lakers"]["has_logo"] is True
    assert by_slug["new-orleans-pelicans"]["has_logo"] is False
    assert by_slug["los-angeles-lakers"]["bg"] == "#552583"
    assert by_slug["los-angeles-lakers"]["alt"] == "#FDB927"


@pytest.mark.parametrize("aspect", list(ASPECT_SIZES))
def test_render_returns_a_png_of_the_requested_size(tmp_path: Path, aspect: str) -> None:
    with _client(tmp_path) as client:
        response = client.post(
            "/api/v1/pronosticos/render",
            json={"left": "los-angeles-lakers", "right": "boston-celtics", "aspect": aspect},
        )

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content.startswith(b"\x89PNG\r\n\x1a\n")
    assert (
        'filename="los-angeles-lakers-vs-boston-celtics-' in response.headers["content-disposition"]
    )
    with Image.open(io.BytesIO(response.content)) as image:
        assert image.size == ASPECT_SIZES[aspect]


def test_render_is_deterministic(tmp_path: Path) -> None:
    payload = {"left": "los-angeles-lakers", "right": "boston-celtics", "aspect": "1:1"}
    with _client(tmp_path) as client:
        first = client.post("/api/v1/pronosticos/render", json=payload)
        second = client.post("/api/v1/pronosticos/render", json=payload)

    assert first.status_code == second.status_code == 200
    assert first.content == second.content


def test_render_rejects_unknown_team(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.post(
            "/api/v1/pronosticos/render",
            json={"left": "no-existe", "right": "boston-celtics", "aspect": "16:9"},
        )

    assert response.status_code == 404
    assert response.json()["error"]["kind"] == "not_found"


def test_render_rejects_a_team_without_logo(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.post(
            "/api/v1/pronosticos/render",
            json={"left": "new-orleans-pelicans", "right": "boston-celtics", "aspect": "16:9"},
        )

    assert response.status_code == 409
    assert response.json()["error"]["kind"] == "not_installed"


def test_render_rejects_the_same_team_on_both_sides(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.post(
            "/api/v1/pronosticos/render",
            json={"left": "boston-celtics", "right": "boston-celtics", "aspect": "16:9"},
        )

    assert response.status_code == 422
    assert response.json()["error"]["kind"] == "invalid_input"


def test_render_rejects_an_unknown_format(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.post(
            "/api/v1/pronosticos/render",
            json={"left": "los-angeles-lakers", "right": "boston-celtics", "aspect": "4:3"},
        )

    assert response.status_code == 422


@pytest.mark.parametrize("split", ["diagonal", "zigzag", "wave"])
def test_render_supports_each_split(tmp_path: Path, split: str) -> None:
    with _client(tmp_path) as client:
        response = client.post(
            "/api/v1/pronosticos/render",
            json={
                "left": "los-angeles-lakers",
                "right": "boston-celtics",
                "aspect": "16:9",
                "split": split,
            },
        )

    assert response.status_code == 200
    with Image.open(io.BytesIO(response.content)) as image:
        assert image.size == ASPECT_SIZES["16:9"]


def test_splits_produce_different_images(tmp_path: Path) -> None:
    payload = {"left": "los-angeles-lakers", "right": "boston-celtics", "aspect": "1:1"}
    with _client(tmp_path) as client:
        images = [
            client.post("/api/v1/pronosticos/render", json={**payload, "split": split}).content
            for split in ("diagonal", "zigzag", "wave")
        ]

    assert len(set(images)) == 3


def test_render_accepts_custom_background_colors(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.post(
            "/api/v1/pronosticos/render",
            json={
                "left": "los-angeles-lakers",
                "right": "boston-celtics",
                "aspect": "16:9",
                "left_color": "#FF0000",
                "right_color": "#0000FF",
            },
        )

    assert response.status_code == 200
    with Image.open(io.BytesIO(response.content)).convert("RGB") as image:
        left = cast(tuple[int, int, int], image.getpixel((40, image.height // 2)))
        right = cast(tuple[int, int, int], image.getpixel((image.width - 40, image.height // 2)))
    assert left[0] > 150 and left[2] < 100
    assert right[2] > 150 and right[0] < 100


def test_render_rejects_a_malformed_color(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.post(
            "/api/v1/pronosticos/render",
            json={
                "left": "los-angeles-lakers",
                "right": "boston-celtics",
                "left_color": "red",
            },
        )

    assert response.status_code == 422


def test_render_rejects_an_unknown_split(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.post(
            "/api/v1/pronosticos/render",
            json={"left": "los-angeles-lakers", "right": "boston-celtics", "split": "spiral"},
        )

    assert response.status_code == 422


def test_logo_endpoint_serves_the_png(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.get("/api/v1/pronosticos/logos/boston-celtics")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content.startswith(b"\x89PNG\r\n\x1a\n")


def test_logo_endpoint_404_when_the_logo_is_missing(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        missing = client.get("/api/v1/pronosticos/logos/new-orleans-pelicans")
        unknown = client.get("/api/v1/pronosticos/logos/no-existe")

    assert missing.status_code == 404
    assert unknown.status_code == 404
