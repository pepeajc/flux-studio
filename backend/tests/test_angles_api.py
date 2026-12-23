"""Angle engine through the API (ADR 0013, B-26): explicit preference, predefined angles, stored
in the history. The development simulator stands in for Qwen (no real weights in tests)."""

import json
from pathlib import Path
from typing import Any, get_args

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.schemas.jobs import CameraAngle
from app.services.batches import ANGLE_LABELS
from app.services.inference.qwen_angles import ANGLES
from tests.conftest import make_settings
from tests.images import image_bytes
from tests.test_generations_api import wait_for_job

ANGLE_PARAMETERS = {"seed": 42, "steps": 8, "guidance": 1.0}


def post_angle(
    client: TestClient,
    *,
    angle: str | None = "left45",
    model_preference: str = "angles",
    lora: dict[str, Any] | None = None,
) -> Any:
    data = {
        "prompt": "Ángulo: 45° a la izquierda",
        "model_preference": model_preference,
        "parameters": json.dumps(ANGLE_PARAMETERS),
    }
    if angle is not None:
        data["angle"] = angle
    if lora is not None:
        data["lora"] = json.dumps(lora)
    return client.post(
        "/api/v1/generations",
        files={"image": ("jugada.png", image_bytes("PNG"), "image/png")},
        data=data,
    )


def test_the_api_angles_are_the_engine_angles() -> None:
    assert set(get_args(CameraAngle)) == set(ANGLES) == set(ANGLE_LABELS)


def test_an_angle_edit_runs_and_keeps_its_angle_in_the_history(client: TestClient) -> None:
    response = post_angle(client, angle="low30")

    assert response.status_code == 202
    body = response.json()
    assert (body["model_preference"], body["angle"]) == ("angles", "low30")
    assert wait_for_job(client, body["job"]["id"])["status"] == "completed"
    stored = client.get(f"/api/v1/history/{body['id']}").json()
    assert stored["angle"] == "low30"
    assert stored["engine"]["simulated"] is True


def test_the_angle_survives_a_restart(tmp_path: Path) -> None:
    settings = make_settings(tmp_path / "storage")
    with TestClient(create_app(settings)) as client:
        body = post_angle(client, angle="high30").json()
        wait_for_job(client, body["job"]["id"])
    with TestClient(create_app(settings)) as client:
        assert client.get(f"/api/v1/history/{body['id']}").json()["angle"] == "high30"


def test_other_edits_have_no_angle(client: TestClient) -> None:
    response = client.post(
        "/api/v1/generations",
        files={"image": ("foto.png", image_bytes("PNG"), "image/png")},
        data={"prompt": "cambia el cielo", "parameters": json.dumps(ANGLE_PARAMETERS)},
    )

    assert response.status_code == 202
    assert response.json()["angle"] is None


def test_the_angle_engine_needs_an_angle(client: TestClient) -> None:
    response = post_angle(client, angle=None)

    assert response.status_code == 422
    assert response.json()["error"]["kind"] == "invalid_input"


def test_an_angle_is_refused_with_another_engine(client: TestClient) -> None:
    response = post_angle(client, model_preference="fast")

    assert response.status_code == 422
    assert response.json()["error"]["kind"] == "invalid_input"


def test_an_unknown_angle_is_refused(client: TestClient) -> None:
    response = post_angle(client, angle="left30")

    assert response.status_code == 422


def test_the_angle_engine_refuses_lora_adapters(client: TestClient) -> None:
    response = post_angle(client, lora={"adapter_id": "abc", "scale": 1.0})

    assert response.status_code == 409
    assert response.json()["error"]["kind"] == "conflict"


def test_without_the_engine_angle_edits_are_refused(tmp_path: Path) -> None:
    settings = make_settings(tmp_path / "storage", enable_mock_provider=False)
    with TestClient(create_app(settings)) as client:
        response = post_angle(client)

    assert response.status_code == 409
    assert response.json()["error"]["kind"] == "not_installed"


@pytest.mark.parametrize("angle", ["high60", "left45low30", "right45low30", "left45high30"])
def test_combined_and_high_angles_are_accepted(client: TestClient, angle: str) -> None:
    response = post_angle(client, angle=angle)
    assert response.status_code == 202
    assert response.json()["angle"] == angle

    preset = client.post("/api/v1/presets", json={"name": angle, "angle": angle})
    assert preset.json()["angle"] == angle
