"""Colour effect as the last step of an edit (B-39): any engine, kept in the history."""

import io
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageChops

from app.main import create_app
from tests.conftest import make_settings
from tests.images import image_bytes
from tests.test_generations_api import wait_for_job

GREYS = {"shadows": "#000000", "midtones": "#808080", "highlights": "#ffffff"}
PARAMETERS = {"seed": 7, "steps": 4, "guidance": 1.0}
EFFECT = {"palette": "ambar", "intensity": 1.0}


def post(
    client: TestClient,
    *,
    effect: Any = None,
    model_preference: str = "fast",
    extra: dict[str, str] | None = None,
) -> Any:
    data = {
        "prompt": "Pon el fondo azul",
        "model_preference": model_preference,
        "parameters": json.dumps(PARAMETERS),
        **(extra or {}),
    }
    if effect is not None:
        data["effect"] = effect if isinstance(effect, str) else json.dumps(effect)
    return client.post(
        "/api/v1/generations",
        files={"image": ("jugada.png", image_bytes("PNG"), "image/png")},
        data=data,
    )


def output_image(client: TestClient, body: dict[str, Any]) -> Image.Image:
    response = client.get(f"/api/v1/assets/{body['output']['id']}")
    assert response.status_code == 200
    return Image.open(io.BytesIO(response.content)).convert("RGB")


def finished(client: TestClient, response: Any) -> dict[str, Any]:
    assert response.status_code == 202, response.text
    assert wait_for_job(client, response.json()["job"]["id"])["status"] == "completed"
    stored: dict[str, Any] = client.get(f"/api/v1/history/{response.json()['id']}").json()
    return stored


def test_the_effect_changes_the_result_and_is_kept_in_the_history(client: TestClient) -> None:
    plain = finished(client, post(client))
    tinted = finished(client, post(client, effect=EFFECT))

    assert plain["effect"] is None
    assert tinted["effect"]["palette"] == "ambar"
    assert tinted["effect"]["intensity"] == 1.0
    assert (tinted["output"]["width"], tinted["output"]["height"]) == (
        plain["output"]["width"],
        plain["output"]["height"],
    )
    difference = ImageChops.difference(output_image(client, plain), output_image(client, tinted))
    assert difference.getbbox() is not None


@pytest.mark.parametrize("preference", ["auto", "fast"])
def test_the_effect_works_with_each_engine(client: TestClient, preference: str) -> None:
    body = finished(client, post(client, effect=EFFECT, model_preference=preference))

    assert body["effect"]["palette"] == "ambar"
    assert output_image(client, body).size == (body["output"]["width"], body["output"]["height"])


def test_the_effect_works_with_the_angle_engine(client: TestClient) -> None:
    response = post(
        client,
        effect=EFFECT,
        model_preference="angles",
        extra={"angle": "left45", "prompt": "Ángulo"},
    )

    assert finished(client, response)["effect"]["palette"] == "ambar"


def test_custom_colours_and_an_automatic_spotlight(client: TestClient) -> None:
    effect = {
        "colors": {"shadows": "#000000", "midtones": "#ff0000", "highlights": "#ffffff"},
        "intensity": 0.5,
        "foci": [
            {"size": 0.3, "strength": 0.8, "ratio": 2.0, "color": "#ff8800"},
            {"x": 0.2, "y": 0.3},
        ],
    }
    body = finished(client, post(client, effect=effect))

    assert body["effect"]["colors"]["midtones"] == "#ff0000"
    first, second = body["effect"]["foci"]
    assert first["x"] is None
    assert (first["size"], first["ratio"]) == (0.3, 2.0)
    assert (second["x"], second["y"], second["ratio"]) == (0.2, 0.3, 1.0)
    assert (first["color"], second["color"]) == ("#ff8800", "#FFFFFF")


def test_the_effect_survives_a_restart(tmp_path: Path) -> None:
    settings = make_settings(tmp_path / "storage")
    with TestClient(create_app(settings)) as client:
        body = finished(client, post(client, effect=EFFECT))
    with TestClient(create_app(settings)) as client:
        stored = client.get(f"/api/v1/history/{body['id']}").json()

    assert stored["effect"]["palette"] == "ambar"


@pytest.mark.parametrize(
    "effect",
    [
        "no es json",
        {},  # neither a palette nor colours
        {
            "palette": "ambar",
            "colors": {"shadows": "#000000", "midtones": "#808080", "highlights": "#ffffff"},
        },
        {"colors": {"shadows": "rojo", "midtones": "#808080", "highlights": "#ffffff"}},
        {"palette": "ambar", "intensity": 1.5},
        {"palette": "ambar", "foci": [{"x": 0.5}]},
        {"palette": "ambar", "foci": [{"ratio": 0.1}]},
        {"palette": "ambar", "foci": [{}] * 6},
    ],
)
def test_an_invalid_effect_is_refused_before_queueing(client: TestClient, effect: Any) -> None:
    response = post(client, effect=effect)

    assert response.status_code == 422
    assert client.get("/api/v1/history").json()["total"] == 0


def test_an_unknown_palette_is_refused(client: TestClient) -> None:
    response = post(client, effect={"palette": "no-existe"})

    assert response.status_code == 404
    assert client.get("/api/v1/history").json()["total"] == 0


def test_an_effect_stored_with_the_old_single_focus_is_still_read(tmp_path: Path) -> None:
    from app.db.repositories import _effect_from_json

    effect = _effect_from_json(
        '{"intensity": 0.5, "palette": "ambar", "colors": null,'
        ' "focus": {"size": 0.2, "strength": 0.6, "x": null, "y": null}}'
    )

    assert effect is not None
    assert [(f.size, f.strength, f.ratio) for f in effect.foci] == [(0.2, 0.6, 1.0)]
    assert effect.foci[0].color == "#FFFFFF"  # rows from before coloured spotlights are white
    assert effect.protect_subject == 0.0  # and from before the player protection: none


def test_the_player_protection_is_kept_with_the_effect(client: TestClient) -> None:
    body = finished(client, post(client, effect={**EFFECT, "protect_subject": 0.6}))

    assert body["effect"]["protect_subject"] == 0.6
    assert finished(client, post(client, effect=EFFECT))["effect"]["protect_subject"] == 0.0


def test_an_out_of_range_protection_is_refused(client: TestClient) -> None:
    assert post(client, effect={**EFFECT, "protect_subject": 1.5}).status_code == 422
