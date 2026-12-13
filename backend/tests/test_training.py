"""Training runs (phase 6): the recipe, the queued work over the shared job queue,
cancellation with a resumable checkpoint, resume and deletion — the subprocess is faked
(mflux would need the real 22 GB weights)."""

import asyncio
import json
import zipfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db.database import Database
from app.main import create_app
from app.services.jobs.manager import JobManager
from app.services.storage.files import FileStore
from app.services.training import (
    ADAPTERS_SUBDIR,
    RUNS_SUBDIR,
    TrainingWork,
    _as_int,
    _parse_line,
    latest_checkpoint,
)
from tests.conftest import make_settings
from tests.images import image_bytes

# Marker files that make a trainable base look installed without any real weights.
DISTILLED_MARKER = "flux-2-klein-4b.safetensors"
BASE_MARKER = "flux-2-klein-base-4b.safetensors"


@pytest.fixture(autouse=True)
def assume_ml_group(monkeypatch: pytest.MonkeyPatch) -> None:
    """The installation check needs the optional `ml` group; these tests use fake weights."""
    monkeypatch.setattr("app.services.training.ml_available", lambda: True)


@contextmanager
def make_client(tmp_path: Path) -> Iterator[tuple[TestClient, Path]]:
    """App with both trainable bases installed (fake weights) and an isolated storage.

    The context manager runs the lifespan: migrations, dirs and the job worker."""
    models = tmp_path / "models"
    for marker in (DISTILLED_MARKER, BASE_MARKER):
        base_dir = models / (
            "FLUX.2-klein-4B" if marker == DISTILLED_MARKER else "FLUX.2-klein-base-4B"
        )
        base_dir.mkdir(parents=True, exist_ok=True)
        (base_dir / marker).write_bytes(b"weights")
    settings = make_settings(
        tmp_path / "storage",
        klein_model_dir=models / "FLUX.2-klein-4B",
        training_base_model_dir=models / "FLUX.2-klein-base-4B",
    )
    with TestClient(create_app(settings)) as client:
        yield client, settings.storage_dir


def app_jobs(client: TestClient) -> JobManager:
    return cast(JobManager, cast(FastAPI, client.app).state.jobs)


def create_dataset(client: TestClient, mode: str = "txt2img", items: int = 2) -> dict[str, Any]:
    response = client.post("/api/v1/datasets", json={"name": "Truco", "mode": mode})
    assert response.status_code == 201, response.text
    dataset = cast(dict[str, Any], response.json())
    for index in range(items):
        data: dict[str, Any] = {"caption": f"caption {index}"}
        files: dict[str, Any] = {"image": (f"obj{index}.png", image_bytes(), "image/png")}
        if mode == "edit":
            files["context"] = (f"ctx{index}.png", image_bytes(), "image/png")
        added = client.post(f"/api/v1/datasets/{dataset['id']}/items", data=data, files=files)
        assert added.status_code == 201, added.text
    return dataset


def launch(client: TestClient, dataset_id: str, base: str = "flux2-klein-4b") -> dict[str, Any]:
    response = client.post(
        "/api/v1/trainings", json={"dataset_id": dataset_id, "base_model": base, "seed": 42}
    )
    assert response.status_code == 202, response.text
    return cast(dict[str, Any], response.json())


def wait_for_terminal(client: TestClient, run_id: str, want: str) -> dict[str, Any]:
    state: dict[str, Any] = {}
    for _ in range(400):
        state = cast(dict[str, Any], client.get(f"/api/v1/trainings/{run_id}").json())
        if state["job"]["status"] == want:
            return state
    raise AssertionError(f"run {run_id} never reached {want}: {state}")


async def fake_run_completes(
    self: TrainingWork, progress: Any, is_cancelled: Any, job: Any
) -> None:
    """Stands in for the subprocess: reports steps and registers a fake final checkpoint."""
    from app.db.repositories import get_training_run

    await progress.loading_model()
    await progress.step(1, 2)
    await progress.step(2, 2)
    run = get_training_run(self._db, self._run_id)
    assert run is not None
    self._checkpoints_dir.mkdir(parents=True, exist_ok=True)
    checkpoint = self._checkpoints_dir / "0000002_checkpoint.zip"
    with zipfile.ZipFile(checkpoint, "w") as bundle:
        bundle.writestr("0000002_adapter.safetensors", b"adapter-weights")
    await progress.saving()
    self._register_adapter(run, checkpoint, 2)


def adapter_rel_path(storage: Path, run_id: str) -> str:
    adapters = storage / ADAPTERS_SUBDIR / run_id
    files = sorted(adapters.glob("*_adapter.safetensors"))
    assert files, f"no adapter file under {adapters}"
    return str(files[0].relative_to(storage))


# --------------------------------------------------------------- trainable bases


def test_trainable_bases_report_installation(tmp_path: Path) -> None:
    with make_client(tmp_path) as (client, _storage):
        response = client.get("/api/v1/trainings/bases")
        assert response.status_code == 200
        bases = {base["id"]: base for base in response.json()}
        assert set(bases) == {"flux2-klein-4b", "flux2-klein-base-4b"}
        assert all(base["installed"] for base in bases.values())
        assert bases["flux2-klein-base-4b"]["supports_edit"] is True
        assert bases["flux2-klein-4b"]["supports_edit"] is False
        # Revisions are registered facts (plan §7), verified against the HF API.
        assert bases["flux2-klein-base-4b"]["revision"].startswith("a3b4f48")
        assert all(base["license"] == "Apache 2.0" for base in bases.values())

    empty = tmp_path / "sin-pesos"
    empty.mkdir()
    settings = make_settings(
        tmp_path / "storage2",
        klein_model_dir=empty,
        training_base_model_dir=empty,
    )
    with TestClient(create_app(settings)) as bare:
        listing = cast(Any, bare.get("/api/v1/trainings/bases").json())
    assert not any(base["installed"] for base in listing)


# ------------------------------------------------------------------- validations


def test_launch_validations(tmp_path: Path) -> None:
    with make_client(tmp_path) as (client, _storage):
        dataset = create_dataset(client)
        empty = create_dataset(client, items=0)

        unknown = client.post(
            "/api/v1/trainings", json={"dataset_id": dataset["id"], "base_model": "flux1"}
        )
        assert unknown.status_code == 422
        no_dataset = client.post(
            "/api/v1/trainings", json={"dataset_id": "nope", "base_model": "flux2-klein-4b"}
        )
        assert no_dataset.status_code == 404
        no_items = client.post(
            "/api/v1/trainings", json={"dataset_id": empty["id"], "base_model": "flux2-klein-4b"}
        )
        assert no_items.status_code == 422

        # Edit datasets need the base that supports edit training.
        edit_dataset = create_dataset(client, mode="edit")
        wrong_base = client.post(
            "/api/v1/trainings",
            json={"dataset_id": edit_dataset["id"], "base_model": "flux2-klein-4b"},
        )
        assert wrong_base.status_code == 422


# --------------------------------------------------------- launch and completion


def test_launch_completes_and_registers_adapter(tmp_path: Path, monkeypatch: Any) -> None:
    with make_client(tmp_path) as (client, storage):
        dataset = create_dataset(client)
        monkeypatch.setattr(TrainingWork, "run", fake_run_completes)

        run = launch(client, dataset["id"], base="flux2-klein-base-4b")
        assert run["base_model"] == "flux2-klein-base-4b"
        assert run["base_revision"].startswith("a3b4f48")
        assert run["seed"] == 42
        assert run["rank"] == 16
        assert run["num_epochs"] == 100
        assert run["job"]["kind"] == "training"

        state = wait_for_terminal(client, run["id"], "completed")
        assert state["latest_checkpoint"] == {"step": 2}
        adapter = state["adapter"]
        assert adapter is not None
        assert adapter["base_revision"].startswith("a3b4f48")
        assert adapter["rank"] == 16
        assert adapter["license"] == "Apache 2.0"
        assert (storage / adapter_rel_path(storage, run["id"])).is_file()

        # The stored recipe is a valid mflux config with absolute paths.
        config = json.loads((storage / RUNS_SUBDIR / run["id"] / "config.json").read_text())
        assert config["model"] == "flux2-klein-base-4b"
        assert config["steps"] == 50  # the base model's timestep count
        assert config["guidance"] == 1.0
        assert config["quantize"] == 8
        assert config["low_ram"] is True
        assert config["gradient_checkpointing"] is True
        assert config["training_loop"] == {"num_epochs": 100, "batch_size": 1}
        assert config["optimizer"] == {"name": "AdamW", "learning_rate": 0.0001}
        assert Path(str(config["data"])).is_dir()  # the exported dataset layout
        assert Path(str(config["checkpoint"]["output_path"])).is_dir()
        assert all(target["rank"] == 16 for target in config["lora_layers"]["targets"])

        listing = cast(dict[str, Any], client.get("/api/v1/trainings").json())
        assert listing["total"] == 1
        assert listing["items"][0]["id"] == run["id"]


def test_dataset_delete_refused_while_runs_reference_it(tmp_path: Path, monkeypatch: Any) -> None:
    with make_client(tmp_path) as (client, _storage):
        dataset = create_dataset(client)
        monkeypatch.setattr(TrainingWork, "run", fake_run_completes)
        run = launch(client, dataset["id"])
        wait_for_terminal(client, run["id"], "completed")
        assert client.delete(f"/api/v1/datasets/{dataset['id']}").status_code == 409


# ---------------------------------------------------------------- cancellation


class FakeStdout:
    """Async iterator over the runner's protocol lines; can close the process at EOF."""

    def __init__(self, process: "FakeProcess", lines: list[bytes]) -> None:
        self._process = process
        self._lines = list(lines)

    def __aiter__(self) -> "FakeStdout":
        return self

    async def __anext__(self) -> bytes:
        if not self._lines:
            if self._process.autoclose:
                self._process._set_code(self._process._return_code)
            raise StopAsyncIteration
        return self._lines.pop(0)


class FakeStderr:
    """What the runner writes to stderr; read() drains it like asyncio does."""

    def __init__(self, data: bytes) -> None:
        self._data = data

    async def read(self) -> bytes:
        return self._data


class FakeProcess:
    """The runner subprocess. With `autoclose`, exiting the stream finishes the process
    (like a runner that ends on its own); otherwise it waits until terminate() (SIGTERM)."""

    def __init__(
        self,
        lines: list[bytes],
        *,
        return_code: int = 0,
        final_lines: list[bytes] | None = None,
        stderr: bytes = b"",
        autoclose: bool = False,
    ) -> None:
        self.autoclose = autoclose
        self.stdout = FakeStdout(self, lines)
        self.stderr_read = stderr
        self.stderr: FakeStderr | None = FakeStderr(stderr) if stderr else None
        self._return_code = return_code
        self._final_lines = final_lines or []
        self.terminated = False
        self.killed = False
        self._finished = False
        self._waiters: list[asyncio.Future[int]] = []

    def terminate(self) -> None:
        self.terminated = True
        self.stdout._lines.extend(self._final_lines)
        self._set_code(3)

    def kill(self) -> None:
        self.killed = True
        self._set_code(-9)

    def _set_code(self, code: int) -> None:
        self._return_code = code
        self._finished = True
        for waiter in self._waiters:
            if not waiter.done():
                waiter.set_result(code)

    async def wait(self) -> int:
        if self._finished:
            return self._return_code
        waiter: asyncio.Future[int] = asyncio.get_running_loop().create_future()
        self._waiters.append(waiter)
        return await waiter

    async def read(self) -> bytes:
        return self.stderr_read


def patch_spawner(monkeypatch: pytest.MonkeyPatch, factory: "FakeProcess | Any") -> None:
    """Makes every queued TrainingWork talk to a fake subprocess (one per run).

    The spawner is typed as the real asyncio one; the fake is structurally close enough,
    hence the cast."""
    make_process: Callable[[], FakeProcess] = factory if callable(factory) else (lambda: factory)
    original_init = TrainingWork.__init__

    def patched_init(self: TrainingWork, *args: Any, **kwargs: Any) -> None:
        original_init(self, *args, **kwargs)
        process = make_process()

        async def spawn(command: list[str]) -> asyncio.subprocess.Process:
            del command
            return cast(asyncio.subprocess.Process, process)

        self._spawner = spawn

    monkeypatch.setattr(TrainingWork, "__init__", patched_init)


def test_cancel_terminates_subprocess_and_stays_resumable(tmp_path: Path, monkeypatch: Any) -> None:
    with make_client(tmp_path) as (client, storage):
        dataset = create_dataset(client)
        created: list[FakeProcess] = []

        def hanging_runner() -> FakeProcess:
            # One step, then the runner waits; on SIGTERM it saves a checkpoint and exits 3.
            process = FakeProcess(
                [b'{"type":"progress","step":1,"total":10}\n'],
                final_lines=[
                    b'{"type":"cancelled","checkpoint":"out/checkpoints/0000001_checkpoint.zip",'
                    b'"step":1}\n'
                ],
            )
            created.append(process)
            return process

        patch_spawner(monkeypatch, hanging_runner)

        run = launch(client, dataset["id"])
        state: dict[str, Any] = {}
        for _ in range(400):
            state = cast(dict[str, Any], client.get(f"/api/v1/trainings/{run['id']}").json())
            if state["job"]["status"] == "running":
                break
        assert state["job"]["status"] == "running", state

        cancelled = client.post(f"/api/v1/jobs/{state['job']['id']}/cancel")
        assert cancelled.status_code == 202
        wait_for_terminal(client, run["id"], "cancelled")
        assert created and all(process.terminated for process in created)
        assert not any(process.killed for process in created)

        state = cast(dict[str, Any], client.get(f"/api/v1/trainings/{run['id']}").json())
        assert state["adapter"] is None
        assert state["job"]["error"] is None

        # mflux wrote a resumable checkpoint: a resume creates a NEW run with the same recipe.
        checkpoints = storage / RUNS_SUBDIR / run["id"] / "checkpoints"
        checkpoints.mkdir(parents=True, exist_ok=True)
        (checkpoints / "0000001_checkpoint.zip").write_bytes(b"zip")
        resumed = client.post(f"/api/v1/trainings/{run['id']}/resume")
        assert resumed.status_code == 202, resumed.text
        new_run = cast(dict[str, Any], resumed.json())
        assert new_run["id"] != run["id"]
        assert new_run["seed"] == 42
        config = json.loads((storage / RUNS_SUBDIR / new_run["id"] / "config.json").read_text())
        # Resumed runs keep writing into the source run's checkpoint directory.
        assert config["checkpoint"]["output_path"] == str(storage / RUNS_SUBDIR / run["id"])
        stopped = client.post(f"/api/v1/jobs/{new_run['job']['id']}/cancel")
        assert stopped.status_code == 202
        wait_for_terminal(client, new_run["id"], "cancelled")


def test_resume_requires_a_checkpoint(tmp_path: Path, monkeypatch: Any) -> None:
    with make_client(tmp_path) as (client, _storage):
        dataset = create_dataset(client)
        # The worker stays busy on a hanging run, so the second run stays queued.
        patch_spawner(
            monkeypatch, lambda: FakeProcess([b'{"type":"progress","step":1,"total":10}\n'])
        )
        busy = launch(client, dataset["id"])
        queued = launch(client, dataset["id"])
        cancelled = client.post(f"/api/v1/jobs/{queued['job']['id']}/cancel")
        assert cancelled.status_code == 202
        state = wait_for_terminal(client, queued["id"], "cancelled")
        assert state["latest_checkpoint"] is None  # never started: nothing to resume
        assert client.post(f"/api/v1/trainings/{queued['id']}/resume").status_code == 422
        assert client.post("/api/v1/trainings/nope/resume").status_code == 404
        client.post(f"/api/v1/jobs/{busy['job']['id']}/cancel")


# -------------------------------------------------------------------- failures


def test_subprocess_error_maps_to_out_of_memory(tmp_path: Path, monkeypatch: Any) -> None:
    with make_client(tmp_path) as (client, _storage):
        dataset = create_dataset(client)
        patch_spawner(
            monkeypatch,
            lambda: FakeProcess(
                [
                    b'{"type":"progress","step":1,"total":10}\n',
                    b'{"type":"error","kind":"out_of_memory","message":"alloc"}\n',
                ],
                return_code=1,
                autoclose=True,
            ),
        )

        run = launch(client, dataset["id"])
        state = wait_for_terminal(client, run["id"], "failed")
        assert state["job"]["error"] is not None
        assert state["job"]["error"]["kind"] == "out_of_memory"
        assert state["adapter"] is None


def test_subprocess_crash_without_protocol_line_fails_generic(
    tmp_path: Path, monkeypatch: Any
) -> None:
    with make_client(tmp_path) as (client, _storage):
        dataset = create_dataset(client)
        patch_spawner(
            monkeypatch,
            lambda: FakeProcess(
                [], return_code=1, stderr=b"Metal allocation failed: 12 GB\n", autoclose=True
            ),
        )

        run = launch(client, dataset["id"])
        state = wait_for_terminal(client, run["id"], "failed")
        assert state["job"]["error"] is not None
        assert state["job"]["error"]["kind"] == "out_of_memory"


# ---------------------------------------------------------------------- delete


def test_delete_run_removes_rows_and_files(tmp_path: Path, monkeypatch: Any) -> None:
    with make_client(tmp_path) as (client, storage):
        dataset = create_dataset(client)
        monkeypatch.setattr(TrainingWork, "run", fake_run_completes)
        run = launch(client, dataset["id"])
        wait_for_terminal(client, run["id"], "completed")
        assert (storage / RUNS_SUBDIR / run["id"]).is_dir()
        adapter_rel = adapter_rel_path(storage, run["id"])

        deleted = client.delete(f"/api/v1/trainings/{run['id']}")
        assert deleted.status_code == 200
        assert deleted.json() == {"deleted": 1}
        assert client.get(f"/api/v1/trainings/{run['id']}").status_code == 404
        assert not (storage / RUNS_SUBDIR / run["id"]).exists()
        assert not (storage / adapter_rel).exists()
        assert client.delete(f"/api/v1/trainings/{run['id']}").status_code == 404


def test_delete_run_refused_while_job_runs(tmp_path: Path, monkeypatch: Any) -> None:
    with make_client(tmp_path) as (client, _storage):
        dataset = create_dataset(client)
        # A subprocess that never finishes: the job stays running, so DELETE is refused.
        patch_spawner(
            monkeypatch, lambda: FakeProcess([b'{"type":"progress","step":1,"total":10}\n'])
        )
        run = launch(client, dataset["id"])
        assert client.delete(f"/api/v1/trainings/{run['id']}").status_code == 409
        assert client.post(f"/api/v1/jobs/{run['job']['id']}/cancel").status_code == 202


# ------------------------------------------------------------------ unit bits


def test_latest_checkpoint_picks_highest_step(tmp_path: Path) -> None:
    # mflux appends a timestamp to the output dir on fresh runs: `<output>_<ts>/checkpoints`.
    suffixed = tmp_path / "run_20261207_095327"
    checkpoints = suffixed / "checkpoints"
    checkpoints.mkdir(parents=True)
    (checkpoints / "0000002_checkpoint.zip").write_bytes(b"x")
    (checkpoints / "0000010_checkpoint.zip").write_bytes(b"x")
    (checkpoints / "0000001_adapter.safetensors").write_bytes(b"x")
    config_json = json.dumps({"checkpoint": {"output_path": str(tmp_path / "run")}})

    files = FileStore(tmp_path / "storage", Database(tmp_path / "db.sqlite"))
    found = latest_checkpoint(files, config_json)
    assert found is not None
    assert found[0] == 10
    assert found[1].name == "0000010_checkpoint.zip"
    missing = json.dumps({"checkpoint": {"output_path": str(tmp_path / "nope")}})
    assert latest_checkpoint(files, missing) is None


def test_protocol_parsers() -> None:
    assert _parse_line(b'{"type":"progress","step":3,"total":9}\n') == {
        "type": "progress",
        "step": 3,
        "total": 9,
    }
    assert _parse_line(b"not json") is None
    assert _parse_line(b"") is None
    assert _as_int(3) == 3
    with pytest.raises(ValueError):
        _as_int("3")
    with pytest.raises(ValueError):
        _as_int(True)
