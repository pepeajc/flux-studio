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


def _wait(client: TestClient, batch_id: str, until: str = "running") -> dict[str, object]:
    import time

    for _ in range(200):
        data = cast(dict[str, object], client.get(f"/api/v1/pronosticos/batch/{batch_id}").json())
        if data["status"] != until:
            return data
        time.sleep(0.02)
    raise AssertionError("the batch did not finish")


def test_batch_renders_every_pair_once_into_a_zip(tmp_path: Path) -> None:
    import zipfile

    teams = ("boston-celtics", "los-angeles-lakers", "miami-heat")
    with _client(tmp_path, logos=teams) as client:
        started = client.post(
            "/api/v1/pronosticos/batch", json={"teams": list(teams), "aspect": "1:1"}
        )
        assert started.status_code == 202
        assert started.json()["total"] == 3

        done = _wait(client, started.json()["id"])
        assert done["status"] == "completed"
        assert done["done"] == 3

        download = client.get(f"/api/v1/pronosticos/batch/{started.json()['id']}/download")
        assert download.status_code == 200
        names = zipfile.ZipFile(io.BytesIO(download.content)).namelist()
        assert sorted(names) == [
            "boston-celtics-vs-los-angeles-lakers-1x1.png",
            "boston-celtics-vs-miami-heat-1x1.png",
            "los-angeles-lakers-vs-miami-heat-1x1.png",
        ]

        assert client.delete(f"/api/v1/pronosticos/batch/{started.json()['id']}").status_code == 204
        assert client.get(f"/api/v1/pronosticos/batch/{started.json()['id']}").status_code == 404


@pytest.mark.parametrize(
    ("teams", "status"),
    [
        (["boston-celtics"], 422),
        (["boston-celtics", "boston-celtics"], 422),
        (["boston-celtics", "no-existe"], 404),
        (["boston-celtics", "new-orleans-pelicans"], 409),
    ],
)
def test_batch_rejects_bad_selections(tmp_path: Path, teams: list[str], status: int) -> None:
    with _client(tmp_path, logos=("boston-celtics", "los-angeles-lakers")) as client:
        response = client.post("/api/v1/pronosticos/batch", json={"teams": teams})

    assert response.status_code == status


def test_batch_unknown_id_and_unfinished_download(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        assert client.get("/api/v1/pronosticos/batch/nope").status_code == 404
        assert client.get("/api/v1/pronosticos/batch/nope/download").status_code == 404
        assert client.delete("/api/v1/pronosticos/batch/nope").status_code == 404


def test_batch_can_be_cancelled_and_only_one_runs_at_a_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import threading

    from app.services.pronosticos.renderer import render_matchup as real

    release = threading.Event()

    def slow(*args: object, **kwargs: object) -> bytes:
        release.wait(5)
        return real(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr("app.services.pronosticos.batch.render_matchup", slow)
    teams = ("boston-celtics", "los-angeles-lakers", "miami-heat")
    with _client(tmp_path, logos=teams) as client:
        first = client.post("/api/v1/pronosticos/batch", json={"teams": list(teams)})
        assert first.status_code == 202
        second = client.post("/api/v1/pronosticos/batch", json={"teams": list(teams)})
        assert second.status_code == 409

        assert client.delete(f"/api/v1/pronosticos/batch/{first.json()['id']}").status_code == 204
        release.set()
        assert _wait(client, first.json()["id"])["status"] == "cancelled"
        download = client.get(f"/api/v1/pronosticos/batch/{first.json()['id']}/download")
        assert download.status_code == 409


def test_gradient_background_is_lighter_on_top_and_darker_at_the_bottom(tmp_path: Path) -> None:
    def left_column(gradient: bool, client: TestClient) -> tuple[int, int]:
        response = client.post(
            "/api/v1/pronosticos/render",
            json={
                "left": "los-angeles-lakers",
                "right": "boston-celtics",
                "aspect": "1:1",
                "gradient": gradient,
            },
        )
        assert response.status_code == 200
        image = Image.open(io.BytesIO(response.content)).convert("L")
        return image.getpixel((40, 60)), image.getpixel((40, 1020))  # type: ignore[return-value]

    with _client(tmp_path) as client:
        flat_top, flat_bottom = left_column(False, client)
        top, bottom = left_column(True, client)

    assert abs(flat_top - flat_bottom) < 40  # flat: only the soft radial light
    assert top - bottom > 60


def _render_png(client: TestClient, **extra: object) -> Image.Image:
    response = client.post(
        "/api/v1/pronosticos/render",
        json={"left": "los-angeles-lakers", "right": "boston-celtics", "aspect": "1:1", **extra},
    )
    assert response.status_code == 200, response.text
    return Image.open(io.BytesIO(response.content)).convert("RGB")


def _diff_box(a: Image.Image, b: Image.Image) -> tuple[int, int, int, int] | None:
    from PIL import ImageChops

    return ImageChops.difference(a, b).getbbox()


def test_center_text_is_optional_and_draws_in_the_middle(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        plain = _render_png(client)
        blank = _render_png(client, text="   ")
        with_text = _render_png(client, text="VS")

    assert _diff_box(plain, blank) is None  # whitespace-only text changes nothing
    box = _diff_box(plain, with_text)
    assert box is not None
    width, height = plain.size
    assert width * 0.3 < (box[0] + box[2]) / 2 < width * 0.7
    assert height * 0.3 < (box[1] + box[3]) / 2 < height * 0.7


def test_center_text_can_be_resized_moved_and_recoloured(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        base = _render_png(client, text="VS")
        bigger = _render_png(client, text="VS", text_size=2.0)
        moved = _render_png(client, text="VS", text_y=0.3)
        red = _render_png(client, text="VS", text_color="#FF0000")
        two_lines = _render_png(client, text="VS\n17 dic")
        plain = _render_png(client)

    def area(image: Image.Image) -> int:
        box = _diff_box(plain, image)
        assert box is not None
        return (box[2] - box[0]) * (box[3] - box[1])

    assert area(bigger) > area(base) * 2
    moved_box, base_box = _diff_box(plain, moved), _diff_box(plain, base)
    assert moved_box is not None and base_box is not None
    assert moved_box[1] > base_box[1] + 200
    assert _diff_box(base, red) is not None
    assert area(two_lines) > area(base)


def test_center_text_is_deterministic_and_long_text_still_fits(tmp_path: Path) -> None:
    long_text = "UN TEXTO MUY MUY LARGO PARA PROBAR"
    with _client(tmp_path) as client:
        first = _render_png(client, text=long_text, text_size=3.0)
        second = _render_png(client, text=long_text, text_size=3.0)
        plain = _render_png(client)

    assert first.tobytes() == second.tobytes()
    box = _diff_box(plain, first)
    assert box is not None
    width = plain.size[0]
    # The text, border aside, never spills over the image edges.
    assert box[0] >= 0 and box[2] <= width and box[2] - box[0] <= width * 0.95


@pytest.mark.parametrize(
    "extra",
    [
        {"text": "a\nb\nc\nd"},
        {"text": "x" * 81},
        {"text": "VS", "text_size": 9},
        {"text": "VS", "text_color": "blanco"},
        {"text": "VS", "text_x": 2},
    ],
)
def test_center_text_rejects_bad_values(tmp_path: Path, extra: dict[str, object]) -> None:
    with _client(tmp_path) as client:
        response = client.post(
            "/api/v1/pronosticos/render",
            json={"left": "los-angeles-lakers", "right": "boston-celtics", **extra},
        )
    assert response.status_code == 422


def test_batch_both_orders_doubles_the_images_and_keeps_the_text(tmp_path: Path) -> None:
    import zipfile

    teams = ("boston-celtics", "los-angeles-lakers", "miami-heat")
    with _client(tmp_path, logos=teams) as client:
        started = client.post(
            "/api/v1/pronosticos/batch",
            json={"teams": list(teams), "aspect": "1:1", "both_orders": True, "text": "VS"},
        )
        assert started.status_code == 202
        assert started.json()["total"] == 6
        done = _wait(client, started.json()["id"])
        assert done["status"] == "completed"
        assert done["done"] == 6

        download = client.get(f"/api/v1/pronosticos/batch/{started.json()['id']}/download")
        archive = zipfile.ZipFile(io.BytesIO(download.content))
        names = archive.namelist()
        assert "boston-celtics-vs-los-angeles-lakers-1x1.png" in names
        assert "los-angeles-lakers-vs-boston-celtics-1x1.png" in names
        assert len(set(names)) == 6

        plain = client.post(
            "/api/v1/pronosticos/render",
            json={"left": "boston-celtics", "right": "los-angeles-lakers", "aspect": "1:1"},
        )
        with_text = Image.open(archive.open("boston-celtics-vs-los-angeles-lakers-1x1.png"))
        assert _diff_box(
            Image.open(io.BytesIO(plain.content)).convert("RGB"), with_text.convert("RGB")
        )
