import base64
import io
import json
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import Settings
from app.db.database import Database
from app.db.repositories import save_job
from app.domain.jobs import Job, JobStatus
from app.main import create_app
from app.services.inference.cloudflare import CloudflareProvider
from tests.conftest import make_settings
from tests.images import image_bytes

TERMINAL = {"completed", "failed", "cancelled"}


def post_edit(
    client: TestClient,
    *,
    prompt: str = "cambia el cielo",
    image: bytes | None = None,
    filename: str = "foto.png",
    parameters: dict[str, Any] | None = None,
    model_preference: str = "auto",
    max_input_side: int | None = None,
) -> Any:
    data: dict[str, str] = {
        "prompt": prompt,
        "model_preference": model_preference,
        "parameters": json.dumps(parameters or {"seed": 42, "steps": 4, "guidance": 3.5}),
    }
    if max_input_side is not None:
        data["max_input_side"] = str(max_input_side)
    return client.post(
        "/api/v1/generations",
        files={"image": (filename, image or image_bytes("PNG"), "image/png")},
        data=data,
    )


def wait_for_job(client: TestClient, job_id: str, timeout: float = 5.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job: dict[str, Any] = client.get(f"/api/v1/jobs/{job_id}").json()
        if job["status"] in TERMINAL:
            return job
        time.sleep(0.01)
    raise AssertionError(f"Job {job_id} did not finish in {timeout}s")


def read_events(client: TestClient, job_id: str) -> list[dict[str, Any]]:
    events = []
    with client.stream("GET", f"/api/v1/jobs/{job_id}/events") as response:
        assert response.headers["content-type"].startswith("text/event-stream")
        current: str | None = None
        for line in response.iter_lines():
            if line.startswith("event:"):
                current = line.split(":", 1)[1].strip()
            elif line.startswith("data:") and current == "job":
                events.append(json.loads(line.split(":", 1)[1]))
    return events


# ------------------------------------------------------------ happy path


def test_edit_runs_to_completion_and_is_stored(client: TestClient) -> None:
    response = post_edit(client, filename="Mi Foto.png")

    assert response.status_code == 202
    created = response.json()
    assert created["job"]["status"] == "queued"
    assert created["prompt"] == "cambia el cielo"
    assert created["input"]["width"] == 320
    assert created["output"] is None

    job = wait_for_job(client, created["job"]["id"])
    assert job["status"] == "completed"
    assert job["error"] is None

    detail = client.get(f"/api/v1/history/{created['id']}").json()
    assert detail["engine"] == {"id": "mock", "name": "Motor simulado", "simulated": True}
    assert detail["seed_used"] == 42
    assert detail["output"]["mime_type"] == "image/png"
    assert detail["output"]["filename"] == "Mi Foto-editada.png"
    assert detail["output_thumbnail"]["mime_type"] == "image/webp"


def test_events_stream_reports_states_in_order_and_closes(client: TestClient) -> None:
    created = post_edit(client).json()
    wait_for_job(client, created["job"]["id"])

    events = read_events(client, created["job"]["id"])

    # The job is already done: the stream sends the current state once and closes.
    assert [e["status"] for e in events] == ["completed"]


def test_events_stream_follows_a_live_job(tmp_path: Path) -> None:
    settings = make_settings(tmp_path / "storage", mock_delay_scale=0.02)
    with TestClient(create_app(settings)) as client:
        created = post_edit(client, parameters={"seed": 1, "steps": 3, "guidance": 3.5}).json()
        statuses = [e["status"] for e in read_events(client, created["job"]["id"])]

    assert statuses[-1] == "completed"
    order = ["queued", "preparing", "loading_model", "running", "saving", "completed"]
    assert [order.index(s) for s in statuses] == sorted(order.index(s) for s in statuses)
    assert "running" in statuses


def test_running_events_carry_real_steps(tmp_path: Path) -> None:
    settings = make_settings(tmp_path / "storage", mock_delay_scale=0.02)
    with TestClient(create_app(settings)) as client:
        created = post_edit(client, parameters={"seed": 1, "steps": 3, "guidance": 3.5}).json()
        running = [e for e in read_events(client, created["job"]["id"]) if e["status"] == "running"]

    assert running
    assert all(e["total_steps"] == 3 and 1 <= e["step"] <= 3 for e in running)


def test_random_seed_is_reported(client: TestClient) -> None:
    created = post_edit(client, parameters={"seed": None, "steps": 2, "guidance": 3.5}).json()
    wait_for_job(client, created["job"]["id"])

    detail = client.get(f"/api/v1/history/{created['id']}").json()
    assert isinstance(detail["seed_used"], int)
    assert detail["parameters"]["seed"] is None


def test_cloud_preference_without_credentials_is_refused(client: TestClient) -> None:
    response = post_edit(client, model_preference="cloud")

    assert response.status_code == 409
    assert response.json()["error"]["kind"] == "not_installed"


def test_cloud_edit_runs_through_the_api_without_steps(tmp_path: Path) -> None:
    settings = make_settings(
        tmp_path / "storage",
        cloudflare_provider_enabled=True,
        cloudflare_account_id="acc",
        cloudflare_api_token="tok",
    )
    buffer = io.BytesIO()
    Image.new("RGB", (1024, 512), (20, 40, 60)).save(buffer, format="JPEG")
    payload = {"success": True, "result": {"image": base64.b64encode(buffer.getvalue()).decode()}}
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json=payload))
    with TestClient(create_app(settings)) as client:
        app = cast(FastAPI, client.app)
        app.state.providers.cloudflare = CloudflareProvider(settings, transport=transport)
        created = post_edit(
            client,
            image=image_bytes("PNG", (1024, 512)),
            model_preference="cloud",
            parameters={"seed": 7, "steps": 4, "guidance": 1.0},
        ).json()
        job = wait_for_job(client, created["job"]["id"])
        detail = client.get(f"/api/v1/history/{created['id']}").json()

    assert job["status"] == "completed"
    assert job["step"] is None and job["total_steps"] is None
    assert detail["engine"]["id"] == "flux2-klein-4b-cloudflare"
    assert (detail["output"]["width"], detail["output"]["height"]) == (1024, 512)


def test_working_size_downscales_the_engine_input_and_keeps_the_original(
    client: TestClient,
) -> None:
    created = post_edit(client, image=image_bytes("PNG", (1600, 800)), max_input_side=400).json()
    wait_for_job(client, created["job"]["id"])

    detail = client.get(f"/api/v1/history/{created['id']}").json()
    # The stored input is the original upload; the mock copies the working copy's size.
    assert (detail["input"]["width"], detail["input"]["height"]) == (1600, 800)
    assert (detail["output"]["width"], detail["output"]["height"]) == (400, 200)


def test_working_size_is_validated_against_the_hard_cap(client: TestClient) -> None:
    response = post_edit(client, max_input_side=10_000)

    assert response.status_code == 422
    assert response.json()["error"]["kind"] == "invalid_input"
    assert "tamaño de trabajo" in response.json()["error"]["message"]


# --------------------------------------------------------------- history


def test_history_lists_newest_first_with_pagination(client: TestClient) -> None:
    ids = []
    for prompt in ("uno", "dos", "tres"):
        created = post_edit(client, prompt=prompt).json()
        wait_for_job(client, created["job"]["id"])
        ids.append(created["id"])

    page = client.get("/api/v1/history", params={"limit": 2}).json()
    assert page["total"] == 3
    assert [item["prompt"] for item in page["items"]] == ["tres", "dos"]

    rest = client.get("/api/v1/history", params={"limit": 2, "offset": 2}).json()
    assert [item["prompt"] for item in rest["items"]] == ["uno"]


def test_history_survives_a_restart(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        created = post_edit(client).json()
        wait_for_job(client, created["job"]["id"])

    with TestClient(create_app(settings)) as restarted:
        page = restarted.get("/api/v1/history").json()
        output_id = page["items"][0]["output"]["id"]
        image = restarted.get(f"/api/v1/assets/{output_id}")

    assert page["total"] == 1
    assert page["items"][0]["job"]["status"] == "completed"
    assert image.status_code == 200


def test_restart_marks_unfinished_jobs_as_interrupted(settings: Settings) -> None:
    db = Database(settings.database_path)
    db.migrate()
    save_job(db, Job(id="halfway", status=JobStatus.RUNNING, created_at=datetime.now(UTC)))

    with TestClient(create_app(settings)) as client:
        job = client.get("/api/v1/jobs/halfway").json()

    assert job["status"] == "failed"
    assert job["error"]["kind"] == "interrupted"


def test_unknown_history_item_is_404(client: TestClient) -> None:
    response = client.get("/api/v1/history/nope")

    assert response.status_code == 404
    assert response.json()["error"]["kind"] == "not_found"


# ---------------------------------------------------------------- assets


def test_assets_are_served_inline_or_as_download(client: TestClient) -> None:
    created = post_edit(client, filename="paisaje.png").json()
    wait_for_job(client, created["job"]["id"])
    output_id = client.get(f"/api/v1/history/{created['id']}").json()["output"]["id"]

    inline = client.get(f"/api/v1/assets/{output_id}")
    download = client.get(f"/api/v1/assets/{output_id}", params={"download": True})

    assert inline.headers["content-type"] == "image/png"
    assert inline.headers["content-disposition"].startswith("inline")
    assert inline.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert download.headers["content-disposition"].startswith("attachment")
    assert 'filename="paisaje-editada.png"' in download.headers["content-disposition"]


def test_unknown_asset_is_404(client: TestClient) -> None:
    assert client.get("/api/v1/assets/../../etc/passwd").status_code == 404
    assert client.get("/api/v1/assets/0123456789abcdef").status_code == 404


# ---------------------------------------------------------------- errors


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"prompt": "   "}, "Describe qué quieres cambiar"),
        ({"prompt": "x" * 1001}, "1000 caracteres"),
        ({"image": b"GIF89a not really"}, "No se pudo leer"),
        ({"image": image_bytes("GIF")}, "Formato no admitido"),
        ({"image": image_bytes("PNG", (40, 40))}, "lado menor"),
        ({"parameters": {"steps": 0}}, "parámetros"),
        ({"parameters": {"seed": -1}}, "parámetros"),
    ],
)
def test_invalid_requests_are_explained(
    client: TestClient, kwargs: dict[str, Any], message: str
) -> None:
    response = post_edit(client, **kwargs)

    assert response.status_code == 422
    assert response.json()["error"]["kind"] == "invalid_input"
    assert message in response.json()["error"]["message"]


def test_oversized_upload_is_rejected(tmp_path: Path) -> None:
    settings = make_settings(tmp_path / "storage", max_upload_bytes=100)
    with TestClient(create_app(settings)) as client:
        response = post_edit(client)

    assert response.status_code == 413
    assert response.json()["error"]["kind"] == "invalid_input"


def test_invalid_input_leaves_no_files_behind(client: TestClient, settings: Settings) -> None:
    post_edit(client, prompt="   ")
    post_edit(client, image=b"nope")

    stored = [p for p in settings.storage_dir.rglob("*") if p.is_file() and p.suffix != ".db"]
    assert [p for p in stored if "flux_studio.db" not in p.name] == []


def test_without_engines_edits_are_refused_as_not_installed(tmp_path: Path) -> None:
    settings = make_settings(tmp_path / "storage", enable_mock_provider=False)
    with TestClient(create_app(settings)) as client:
        response = post_edit(client)
        models = client.get("/api/v1/models").json()

    assert response.status_code == 409
    assert response.json()["error"]["kind"] == "not_installed"
    assert models["simulated_engine_available"] is False


@pytest.mark.parametrize(
    ("keyword", "kind"), [("#fallo", "inference"), ("#memoria", "out_of_memory")]
)
def test_engine_failures_keep_their_kind(client: TestClient, keyword: str, kind: str) -> None:
    created = post_edit(client, prompt=f"prueba {keyword}").json()

    job = wait_for_job(client, created["job"]["id"])
    detail = client.get(f"/api/v1/history/{created['id']}").json()

    assert job["status"] == "failed"
    assert job["error"]["kind"] == kind
    assert detail["output"] is None
    assert detail["engine"]["id"] == "mock"  # the failed engine is still recorded


# ---------------------------------------------------------------- cancel


@pytest.fixture
def slow_client(tmp_path: Path) -> Iterator[TestClient]:
    settings = make_settings(tmp_path / "storage", mock_delay_scale=0.2)
    with TestClient(create_app(settings)) as client:
        yield client


def test_cancel_stops_the_job_without_output(slow_client: TestClient) -> None:
    created = post_edit(slow_client).json()

    response = slow_client.post(f"/api/v1/jobs/{created['job']['id']}/cancel")
    job = wait_for_job(slow_client, created["job"]["id"])

    assert response.status_code == 202
    assert job["status"] == "cancelled"
    assert slow_client.get(f"/api/v1/history/{created['id']}").json()["output"] is None


def test_queued_jobs_can_be_cancelled_while_another_runs(slow_client: TestClient) -> None:
    first = post_edit(slow_client).json()
    second = post_edit(slow_client).json()

    slow_client.post(f"/api/v1/jobs/{second['job']['id']}/cancel")

    assert wait_for_job(slow_client, second["job"]["id"])["status"] == "cancelled"
    assert wait_for_job(slow_client, first["job"]["id"])["status"] == "completed"


def test_cancelling_a_finished_job_is_a_conflict(client: TestClient) -> None:
    created = post_edit(client).json()
    wait_for_job(client, created["job"]["id"])

    response = client.post(f"/api/v1/jobs/{created['job']['id']}/cancel")

    assert response.status_code == 409
    assert response.json()["error"]["kind"] == "conflict"


def test_unknown_job_is_404(client: TestClient) -> None:
    assert client.get("/api/v1/jobs/nope").status_code == 404


# ---------------------------------------------------------------- delete


def stored_files(settings: Settings) -> list[Path]:
    """Asset files only: the SQLite database and its WAL/SHM sidecars do not count."""
    return [
        p for p in settings.storage_dir.rglob("*") if p.is_file() and "flux_studio.db" not in p.name
    ]


def test_delete_generation_removes_rows_and_files(client: TestClient, settings: Settings) -> None:
    first = post_edit(client, filename="borrable.png").json()
    second = post_edit(client, filename="se-queda.png").json()
    wait_for_job(client, first["job"]["id"])
    wait_for_job(client, second["job"]["id"])
    assert len(stored_files(settings)) == 8  # input + thumbnail + output + output thumbnail

    response = client.delete(f"/api/v1/history/{first['id']}")

    assert response.status_code == 200
    assert response.json() == {"deleted": 1}
    assert client.get(f"/api/v1/history/{first['id']}").status_code == 404
    history = client.get("/api/v1/history").json()
    assert [item["id"] for item in history["items"]] == [second["id"]]
    assert history["total"] == 1
    remaining = stored_files(settings)
    assert len(remaining) == 4  # only the other edit's input, thumbnails and output


def test_delete_unknown_generation_is_404(client: TestClient) -> None:
    response = client.delete("/api/v1/history/nope")

    assert response.status_code == 404
    assert response.json()["error"]["kind"] == "not_found"


def test_delete_refuses_while_the_job_runs(slow_client: TestClient) -> None:
    created = post_edit(slow_client).json()

    response = slow_client.delete(f"/api/v1/history/{created['id']}")

    assert response.status_code == 409
    assert response.json()["error"]["kind"] == "conflict"
    assert slow_client.get(f"/api/v1/history/{created['id']}").status_code == 200

    slow_client.post(f"/api/v1/jobs/{created['job']['id']}/cancel")
    assert wait_for_job(slow_client, created["job"]["id"])["status"] == "cancelled"

    response = slow_client.delete(f"/api/v1/history/{created['id']}")
    assert response.status_code == 200


def test_clear_history_deletes_everything(client: TestClient, settings: Settings) -> None:
    for name in ("a.png", "b.png"):
        post_edit(client, filename=name)
        wait_for_job(client, client.get("/api/v1/history").json()["items"][0]["job"]["id"])

    response = client.delete("/api/v1/history")

    assert response.status_code == 200
    assert response.json() == {"deleted": 2}
    assert client.get("/api/v1/history").json()["total"] == 0
    assert stored_files(settings) == []


def test_clear_history_refuses_while_a_job_runs(slow_client: TestClient) -> None:
    finished = post_edit(slow_client).json()
    wait_for_job(slow_client, finished["job"]["id"])
    post_edit(slow_client)  # queued: the worker is busy with the slow mock

    response = slow_client.delete("/api/v1/history")

    assert response.status_code == 409
    assert response.json()["error"]["kind"] == "conflict"
    assert slow_client.get("/api/v1/history").json()["total"] == 2
