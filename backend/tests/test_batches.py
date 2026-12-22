"""Presets and batches for ContentCreator (B-40, ADR 0019). The simulator stands in for the
angle engine; effect-only images run the real colour effect."""

import io
import json
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageChops

from app.domain.batches import (
    ANGLE_SECONDS_PER_IMAGE,
    EFFECT_SECONDS_PER_IMAGE,
    BatchItemStatus,
    BatchStatus,
    batch_status,
)
from app.main import create_app
from tests.conftest import make_settings
from tests.images import image_bytes

EFFECT = {"palette": "ambar", "intensity": 1.0}
FINISHED = {"completed", "partial", "failed", "cancelled"}


def create_preset(client: TestClient, **body: Any) -> dict[str, Any]:
    response = client.post("/api/v1/presets", json={"name": "Portada", **body})
    assert response.status_code == 201, response.text
    created: dict[str, Any] = response.json()
    return created


def post_batch(
    client: TestClient,
    preset_id: str,
    count: int = 2,
    refs: list[str] | None = None,
    extra: dict[str, str] | None = None,
) -> Any:
    files = [("images", (f"foto-{i}.png", image_bytes("PNG"), "image/png")) for i in range(count)]
    return client.post(
        "/api/v1/batches",
        files=files,
        data={
            "preset_id": preset_id,
            "refs": json.dumps(refs if refs is not None else [f"img-{i}" for i in range(count)]),
            **(extra or {}),
        },
    )


def wait_for_batch(client: TestClient, batch_id: str, timeout: float = 10.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        batch: dict[str, Any] = client.get(f"/api/v1/batches/{batch_id}").json()
        if batch["status"] in FINISHED:
            return batch
        time.sleep(0.02)
    raise AssertionError(f"Batch {batch_id} did not finish in {timeout}s")


def image_at(client: TestClient, asset_id: str) -> Image.Image:
    response = client.get(f"/api/v1/assets/{asset_id}")
    assert response.status_code == 200
    return Image.open(io.BytesIO(response.content)).convert("RGB")


@pytest.fixture
def slow_client(tmp_path: Path) -> Iterator[TestClient]:
    settings = make_settings(tmp_path / "storage", mock_delay_scale=0.2)
    with TestClient(create_app(settings)) as client:
        yield client


# ----------------------------------------------------------------- presets


def test_a_preset_is_saved_with_its_estimate(client: TestClient) -> None:
    effect_only = create_preset(client, name="Color", effect=EFFECT)
    angled = create_preset(client, name="Ángulo y color", angle="left45", effect=EFFECT)

    assert effect_only["angle"] is None
    assert effect_only["effect"]["palette"] == "ambar"
    assert (effect_only["uses_angle_engine"], effect_only["estimated_seconds_per_image"]) == (
        False,
        EFFECT_SECONDS_PER_IMAGE,
    )
    assert (angled["uses_angle_engine"], angled["estimated_seconds_per_image"]) == (
        True,
        ANGLE_SECONDS_PER_IMAGE,
    )
    names = [p["name"] for p in client.get("/api/v1/presets").json()]
    assert names == ["Ángulo y color", "Color"]


def test_a_preset_needs_an_angle_or_an_effect(client: TestClient) -> None:
    response = client.post("/api/v1/presets", json={"name": "Vacío"})

    assert response.status_code == 422
    assert response.json()["error"]["kind"] == "invalid_input"


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"name": "X", "effect": {"palette": "no-existe"}}, 404),
        ({"name": "X", "effect": {"intensity": 0.5}}, 422),  # neither palette nor colours
        ({"name": "X", "angle": "sideways"}, 422),
        ({"name": "   ", "angle": "left45"}, 422),
    ],
)
def test_a_bad_preset_is_refused(client: TestClient, body: dict[str, Any], code: int) -> None:
    assert client.post("/api/v1/presets", json=body).status_code == code


def test_preset_names_are_unique_ignoring_case(client: TestClient) -> None:
    create_preset(client, name="Portada", effect=EFFECT)

    for name in ("portada", "PORTADA", "Pórtada"):
        response = client.post("/api/v1/presets", json={"name": name, "angle": "low30"})
        assert response.status_code == 409


def test_a_preset_is_replaced_and_deleted(client: TestClient) -> None:
    preset = create_preset(client, effect=EFFECT)

    updated = client.put(
        f"/api/v1/presets/{preset['id']}", json={"name": "Portada", "angle": "high30"}
    ).json()
    assert (updated["angle"], updated["effect"]) == ("high30", None)
    assert updated["created_at"] == preset["created_at"]

    assert client.delete(f"/api/v1/presets/{preset['id']}").status_code == 204
    assert client.delete(f"/api/v1/presets/{preset['id']}").status_code == 404
    assert client.put(f"/api/v1/presets/{preset['id']}", json=updated).status_code == 404


# ----------------------------------------------------------------- batches


def test_an_effect_batch_runs_every_image_and_keeps_the_refs(client: TestClient) -> None:
    preset = create_preset(client, effect=EFFECT)

    response = post_batch(
        client, preset["id"], 3, extra={"label": "Artículo 42", "source": "contentcreator"}
    )

    assert response.status_code == 202, response.text
    created = response.json()
    assert created["status"] == "queued"
    assert created["editor_path"] == f"/lotes/{created['id']}"
    assert created["estimated_seconds_remaining"] == 3 * EFFECT_SECONDS_PER_IMAGE
    batch = wait_for_batch(client, created["id"])
    assert (batch["status"], batch["total"], batch["done"], batch["failed"]) == (
        "completed",
        3,
        3,
        0,
    )
    assert (batch["label"], batch["source"]) == ("Artículo 42", "contentcreator")
    assert batch["estimated_seconds_remaining"] is None
    assert batch["finished_at"] is not None
    assert [i["external_ref"] for i in batch["items"]] == ["img-0", "img-1", "img-2"]
    item = batch["items"][0]
    assert item["generation_id"] is None
    difference = ImageChops.difference(
        image_at(client, item["input_asset_id"]), image_at(client, item["output_asset_id"])
    )
    assert difference.getbbox() is not None
    assert client.get(f"/api/v1/assets/{item['output_thumbnail_id']}").status_code == 200
    # Only-effect images do not go to the history.
    assert client.get("/api/v1/history").json()["total"] == 0


def test_an_angle_batch_goes_through_the_angle_engine_and_the_history(client: TestClient) -> None:
    preset = create_preset(client, angle="right45", effect=EFFECT)

    batch = wait_for_batch(client, post_batch(client, preset["id"], 1).json()["id"])

    item = batch["items"][0]
    assert batch["status"] == "completed"
    generation = client.get(f"/api/v1/history/{item['generation_id']}").json()
    assert (generation["angle"], generation["model_preference"]) == ("right45", "angles")
    assert generation["effect"]["palette"] == "ambar"
    assert generation["output"]["id"] == item["output_asset_id"]
    # It shares its images with the batch: the history cannot delete it on its own.
    assert client.delete(f"/api/v1/history/{generation['id']}").status_code == 409
    assert client.delete("/api/v1/history").json()["deleted"] == 0
    assert client.get(f"/api/v1/history/{generation['id']}").status_code == 200


def test_the_batch_keeps_its_copy_of_the_preset(client: TestClient) -> None:
    preset = create_preset(client, effect=EFFECT)
    batch = wait_for_batch(client, post_batch(client, preset["id"], 1).json()["id"])

    client.put(f"/api/v1/presets/{preset['id']}", json={"name": "Otro", "angle": "low30"})
    client.delete(f"/api/v1/presets/{preset['id']}")

    stored = client.get(f"/api/v1/batches/{batch['id']}").json()
    assert (stored["preset"]["name"], stored["preset"]["angle"]) == ("Portada", None)
    assert stored["preset"]["effect"]["palette"] == "ambar"


@pytest.mark.parametrize(
    ("refs", "count"),
    [
        (["solo-una"], 2),
        (["a", ""], 2),
        (["a", "x" * 201], 2),
    ],
)
def test_refs_must_match_the_images(client: TestClient, refs: list[str], count: int) -> None:
    preset = create_preset(client, effect=EFFECT)

    response = post_batch(client, preset["id"], count, refs=refs)

    assert response.status_code == 422


def test_refs_must_be_a_json_list(client: TestClient) -> None:
    preset = create_preset(client, effect=EFFECT)

    response = client.post(
        "/api/v1/batches",
        files=[("images", ("a.png", image_bytes("PNG"), "image/png"))],
        data={"preset_id": preset["id"], "refs": "a"},
    )

    assert response.status_code == 422


def test_an_unreadable_image_is_named_and_nothing_is_stored(client: TestClient) -> None:
    preset = create_preset(client, effect=EFFECT)

    response = client.post(
        "/api/v1/batches",
        files=[
            ("images", ("buena.png", image_bytes("PNG"), "image/png")),
            ("images", ("rota.png", b"no es una imagen", "image/png")),
        ],
        data={"preset_id": preset["id"], "refs": json.dumps(["a", "b"])},
    )

    assert response.status_code == 422
    assert "rota.png" in response.json()["error"]["message"]
    assert client.get("/api/v1/batches").json()["total"] == 0
    assert client.get("/api/v1/maintenance/storage").json()["total_bytes"] < 200_000


def test_an_unknown_preset_is_refused(client: TestClient) -> None:
    assert post_batch(client, "no-existe", 1).status_code == 404


def test_an_angle_preset_without_the_angle_engine_is_refused(tmp_path: Path) -> None:
    settings = make_settings(tmp_path / "storage", enable_mock_provider=False)
    with TestClient(create_app(settings)) as client:
        preset = create_preset(client, angle="left45")

        response = post_batch(client, preset["id"], 1)

        assert response.status_code == 409
        assert response.json()["error"]["kind"] == "not_installed"
        assert client.get("/api/v1/batches").json()["total"] == 0


def test_batches_are_listed_newest_first(client: TestClient) -> None:
    preset = create_preset(client, effect=EFFECT)
    first = post_batch(client, preset["id"], 1).json()
    second = post_batch(client, preset["id"], 1).json()

    page = client.get("/api/v1/batches?limit=1").json()

    assert page["total"] == 2
    assert [b["id"] for b in page["items"]] == [second["id"]]
    assert first["id"] != second["id"]


def test_an_unknown_batch_is_not_found(client: TestClient) -> None:
    for response in (
        client.get("/api/v1/batches/nope"),
        client.post("/api/v1/batches/nope/cancel"),
        client.delete("/api/v1/batches/nope"),
        client.post("/api/v1/batches/nope/items/nope/rerun"),
    ):
        assert response.status_code == 404


# ------------------------------------------------------------ rerun


def test_rerun_with_an_override_replaces_the_result(client: TestClient) -> None:
    preset = create_preset(client, effect=EFFECT)
    batch = wait_for_batch(client, post_batch(client, preset["id"], 2).json()["id"])
    item = batch["items"][0]
    override = {"effect": {"palette": "ambar", "intensity": 0.2}}

    response = client.post(f"/api/v1/batches/{batch['id']}/items/{item['id']}/rerun", json=override)

    assert response.status_code == 202, response.text
    assert response.json()["status"] == "queued"
    assert response.json()["output_asset_id"] is None
    rerun = wait_for_batch(client, batch["id"])["items"][0]
    assert rerun["status"] == "completed"
    assert rerun["override"]["effect"]["intensity"] == 0.2
    assert rerun["output_asset_id"] != item["output_asset_id"]
    assert client.get(f"/api/v1/assets/{item['output_asset_id']}").status_code == 404
    assert client.get(f"/api/v1/assets/{item['input_asset_id']}").status_code == 200


def test_rerun_without_a_body_uses_the_preset_again(client: TestClient) -> None:
    preset = create_preset(client, effect=EFFECT)
    batch = wait_for_batch(client, post_batch(client, preset["id"], 1).json()["id"])
    item = batch["items"][0]

    client.post(f"/api/v1/batches/{batch['id']}/items/{item['id']}/rerun")

    rerun = wait_for_batch(client, batch["id"])["items"][0]
    assert (rerun["status"], rerun["override"]) == ("completed", None)


def test_rerun_with_an_angle_replaces_the_history_entry(client: TestClient) -> None:
    preset = create_preset(client, angle="left45")
    batch = wait_for_batch(client, post_batch(client, preset["id"], 1).json()["id"])
    item = batch["items"][0]

    client.post(
        f"/api/v1/batches/{batch['id']}/items/{item['id']}/rerun",
        json={"angle": "high30", "effect": EFFECT},
    )

    rerun = wait_for_batch(client, batch["id"])["items"][0]
    assert rerun["generation_id"] not in (None, item["generation_id"])
    assert client.get(f"/api/v1/history/{item['generation_id']}").status_code == 404
    assert client.get(f"/api/v1/history/{rerun['generation_id']}").json()["angle"] == "high30"


def test_rerun_is_refused_while_the_image_runs(slow_client: TestClient) -> None:
    preset = create_preset(slow_client, angle="left45")
    batch = post_batch(slow_client, preset["id"], 1).json()

    response = slow_client.post(
        f"/api/v1/batches/{batch['id']}/items/{batch['items'][0]['id']}/rerun"
    )

    assert response.status_code == 409
    slow_client.post(f"/api/v1/batches/{batch['id']}/cancel")
    wait_for_batch(slow_client, batch["id"])


# ---------------------------------------------------------- cancel and delete


def test_cancel_stops_the_queued_images(slow_client: TestClient) -> None:
    preset = create_preset(slow_client, angle="left45")
    batch = post_batch(slow_client, preset["id"], 3).json()

    response = slow_client.post(f"/api/v1/batches/{batch['id']}/cancel")

    assert response.status_code == 202
    finished = wait_for_batch(slow_client, batch["id"])
    assert finished["status"] == "cancelled"
    assert {i["status"] for i in finished["items"]} == {"cancelled"}


def test_delete_is_refused_while_running_and_removes_everything_after(
    slow_client: TestClient,
) -> None:
    preset = create_preset(slow_client, angle="left45")
    batch = post_batch(slow_client, preset["id"], 1).json()

    assert slow_client.delete(f"/api/v1/batches/{batch['id']}").status_code == 409

    slow_client.post(f"/api/v1/batches/{batch['id']}/cancel")
    item = wait_for_batch(slow_client, batch["id"])["items"][0]
    response = slow_client.delete(f"/api/v1/batches/{batch['id']}")

    assert response.json() == {"deleted": 1}
    assert slow_client.get(f"/api/v1/batches/{batch['id']}").status_code == 404
    assert slow_client.get(f"/api/v1/assets/{item['input_asset_id']}").status_code == 404
    assert slow_client.get(f"/api/v1/history/{item['generation_id']}").status_code == 404


def test_a_completed_batch_is_deleted_with_its_results(client: TestClient) -> None:
    preset = create_preset(client, effect=EFFECT)
    batch = wait_for_batch(client, post_batch(client, preset["id"], 2).json()["id"])

    client.delete(f"/api/v1/batches/{batch['id']}")

    for item in batch["items"]:
        assert client.get(f"/api/v1/assets/{item['output_asset_id']}").status_code == 404
    usage = client.get("/api/v1/maintenance/storage").json()
    assert usage["unreferenced_assets"] == 0
    assert usage["orphan_files"] == 0


def test_maintenance_keeps_the_images_of_a_batch(client: TestClient) -> None:
    preset = create_preset(client, effect=EFFECT)
    batch = wait_for_batch(client, post_batch(client, preset["id"], 1).json()["id"])

    assert client.post("/api/v1/maintenance/cleanup").status_code == 200

    item = client.get(f"/api/v1/batches/{batch['id']}").json()["items"][0]
    assert client.get(f"/api/v1/assets/{item['input_asset_id']}").status_code == 200
    assert client.get(f"/api/v1/assets/{item['output_asset_id']}").status_code == 200


def test_maintenance_waits_for_a_running_batch(slow_client: TestClient) -> None:
    preset = create_preset(slow_client, angle="left45")
    batch = post_batch(slow_client, preset["id"], 1).json()

    assert slow_client.post("/api/v1/maintenance/cleanup").status_code == 409
    slow_client.post(f"/api/v1/batches/{batch['id']}/cancel")
    wait_for_batch(slow_client, batch["id"])


def test_unfinished_images_are_interrupted_by_a_restart(tmp_path: Path) -> None:
    settings = make_settings(tmp_path / "storage", mock_delay_scale=0.5)
    with TestClient(create_app(settings)) as client:
        preset = create_preset(client, angle="left45")
        batch = post_batch(client, preset["id"], 2).json()

    with TestClient(create_app(settings)) as client:
        stored = client.get(f"/api/v1/batches/{batch['id']}").json()
        assert stored["status"] == "failed"
        assert {i["error_kind"] for i in stored["items"]} == {"interrupted"}
        # Each image can be run again.
        item = stored["items"][0]
        rerun = client.post(f"/api/v1/batches/{batch['id']}/items/{item['id']}/rerun")
        assert rerun.status_code == 202


# ------------------------------------------------------------ batch status


@pytest.mark.parametrize(
    ("items", "expected"),
    [
        ([], BatchStatus.QUEUED),
        (["queued", "queued"], BatchStatus.QUEUED),
        (["completed", "queued"], BatchStatus.RUNNING),
        (["running", "queued"], BatchStatus.RUNNING),
        (["completed", "completed"], BatchStatus.COMPLETED),
        (["completed", "failed"], BatchStatus.PARTIAL),
        (["completed", "cancelled"], BatchStatus.PARTIAL),
        (["failed", "cancelled"], BatchStatus.FAILED),
        (["cancelled", "cancelled"], BatchStatus.CANCELLED),
    ],
)
def test_batch_status_comes_from_its_images(items: list[str], expected: BatchStatus) -> None:
    assert batch_status([BatchItemStatus(s) for s in items]) is expected
