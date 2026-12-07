"""LoRA adapters in the editor (phase 6, ADR 0011): GET /loras and edits with an adapter.

The real engines are disabled in tests, so edits run on the simulated engine; which engine an
adapter maps to is checked on the registry directly.
"""

import json
import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.errors import AppError
from app.db.database import Database
from app.db.repositories import insert_dataset, insert_lora_adapter, insert_training_run, utc_now
from app.domain.datasets import Dataset, DatasetMode
from app.domain.training import LoraAdapter, TrainingRun, get_trainable_base
from app.services.inference.registry import ProviderRegistry
from tests.conftest import make_settings
from tests.images import image_bytes
from tests.test_generations_api import wait_for_job


def seed_adapter(
    settings: Settings,
    *,
    base_model: str = "flux2-klein-base-4b",
    revision: str | None = None,
    dataset_name: str = "Acuarelas",
) -> LoraAdapter:
    """A completed run's adapter, as TrainingWork registers it (rows plus file)."""
    db = Database(settings.database_path)
    base = get_trainable_base(base_model)
    assert base is not None
    now = utc_now()
    mode = DatasetMode.EDIT if base.supports_edit else DatasetMode.TXT2IMG
    dataset = Dataset(
        id=uuid.uuid4().hex, name=dataset_name, mode=mode, created_at=now, updated_at=now
    )
    insert_dataset(db, dataset)
    run = TrainingRun(
        id=uuid.uuid4().hex,
        job_id=None,  # type: ignore[arg-type]  # the row allows it; no job needed here
        dataset_id=dataset.id,
        mode=mode,
        base_model=base_model,
        base_revision=revision or base.revision,
        config_json="{}",
        created_at=now,
        updated_at=now,
    )
    insert_training_run(db, run)
    rel_path = f"lora_adapters/{run.id}/0000010_adapter.safetensors"
    path = settings.storage_dir / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"adapter")
    adapter = LoraAdapter(
        id=uuid.uuid4().hex,
        run_id=run.id,
        base_model=base_model,
        base_revision=revision or base.revision,
        mode=mode,
        rank=8,
        rel_path=rel_path,
        size_bytes=7,
        license=base.license,
        created_at=now,
    )
    insert_lora_adapter(db, adapter)
    return adapter


def post_lora_edit(
    client: TestClient,
    lora: dict[str, Any] | str,
    *,
    model_preference: str = "auto",
    parameters: dict[str, Any] | None = None,
) -> Any:
    return client.post(
        "/api/v1/generations",
        files={"image": ("foto.png", image_bytes("PNG"), "image/png")},
        data={
            "prompt": "estilo acuarela",
            "model_preference": model_preference,
            "parameters": json.dumps(parameters or {"seed": 1, "steps": 4, "guidance": 1.0}),
            "lora": lora if isinstance(lora, str) else json.dumps(lora),
        },
    )


# ------------------------------------------------------------------ GET /loras


def test_list_loras_is_empty_without_adapters(client: TestClient) -> None:
    response = client.get("/api/v1/loras")

    assert response.status_code == 200
    assert response.json() == []


def test_list_loras_describes_origin_and_engine(client: TestClient, settings: Settings) -> None:
    adapter = seed_adapter(settings)

    [item] = client.get("/api/v1/loras").json()

    assert item["id"] == adapter.id
    assert item["run_id"] == adapter.run_id
    assert item["dataset_name"] == "Acuarelas"
    assert item["base_label"] == "FLUX.2 Klein Base 4B"
    assert item["engine_id"] == "flux2-klein-base-4b"
    assert item["engine_installed"] is False  # real engines are disabled in tests
    assert item["mode"] == "edit"
    assert item["license"] == "Apache 2.0"


# ----------------------------------------------------------- edits with LoRA


def test_edit_with_lora_records_it(client: TestClient, settings: Settings) -> None:
    adapter = seed_adapter(settings)

    response = post_lora_edit(client, {"adapter_id": adapter.id, "scale": 0.75})

    assert response.status_code == 202
    created = response.json()
    assert created["lora"] == {"adapter_id": adapter.id, "scale": 0.75}
    assert wait_for_job(client, created["job"]["id"])["status"] == "completed"
    [item] = client.get("/api/v1/history").json()["items"]
    assert item["lora"] == {"adapter_id": adapter.id, "scale": 0.75}
    assert item["engine"]["simulated"] is True


def test_edit_without_lora_reports_none(client: TestClient) -> None:
    response = client.post(
        "/api/v1/generations",
        files={"image": ("foto.png", image_bytes("PNG"), "image/png")},
        data={"prompt": "cambia el cielo"},
    )

    assert response.status_code == 202
    assert response.json()["lora"] is None


def test_history_keeps_the_lora_after_its_run_is_deleted(
    client: TestClient, settings: Settings
) -> None:
    adapter = seed_adapter(settings)
    created = post_lora_edit(client, {"adapter_id": adapter.id}).json()
    wait_for_job(client, created["job"]["id"])

    assert client.delete(f"/api/v1/trainings/{adapter.run_id}").status_code == 200

    [item] = client.get("/api/v1/history").json()["items"]
    assert item["lora"] == {"adapter_id": adapter.id, "scale": 1.0}
    assert client.get("/api/v1/loras").json() == []


def test_quality_cannot_apply_a_lora(client: TestClient, settings: Settings) -> None:
    adapter = seed_adapter(settings)

    response = post_lora_edit(client, {"adapter_id": adapter.id}, model_preference="quality")

    assert response.status_code == 409
    assert response.json()["error"]["kind"] == "conflict"


def test_fast_only_applies_adapters_of_its_own_base(client: TestClient, settings: Settings) -> None:
    base_adapter = seed_adapter(settings)
    distilled_adapter = seed_adapter(settings, base_model="flux2-klein-4b", dataset_name="Estilo")

    refused = post_lora_edit(client, {"adapter_id": base_adapter.id}, model_preference="fast")
    accepted = post_lora_edit(client, {"adapter_id": distilled_adapter.id}, model_preference="fast")

    assert refused.status_code == 409  # never swapped for Klein Base behind the user's back
    assert refused.json()["error"]["kind"] == "conflict"
    assert accepted.status_code == 202


def test_unknown_adapter_is_invalid(client: TestClient) -> None:
    response = post_lora_edit(client, {"adapter_id": "nope"})

    assert response.status_code == 422
    assert response.json()["error"]["kind"] == "invalid_input"


@pytest.mark.parametrize(
    "lora", ["{not json", {"adapter_id": ""}, {"adapter_id": "x", "scale": 2.5}]
)
def test_malformed_lora_is_invalid(client: TestClient, lora: Any) -> None:
    response = post_lora_edit(client, lora)

    assert response.status_code == 422
    assert response.json()["error"]["kind"] == "invalid_input"


def test_adapter_of_another_revision_is_refused(client: TestClient, settings: Settings) -> None:
    adapter = seed_adapter(settings, revision="0" * 40)

    response = post_lora_edit(client, {"adapter_id": adapter.id})

    assert response.status_code == 409
    assert "otra revisión" in response.json()["error"]["message"]
    assert client.get("/api/v1/history").json()["total"] == 0  # nothing stored


# ------------------------------------------------------- engine per adapter base


def _installed_registry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **overrides: Any) -> Any:
    monkeypatch.setattr("app.services.inference.mflux_engine.ml_available", lambda: True)
    klein = tmp_path / "klein"
    klein.mkdir(parents=True)
    (klein / "flux-2-klein-4b.safetensors").write_bytes(b"w")
    base = tmp_path / "base"
    base.mkdir(parents=True)
    (base / "flux-2-klein-base-4b.safetensors").write_bytes(b"w")
    values: dict[str, Any] = {
        "klein_provider_enabled": True,
        "klein_model_dir": klein,
        "klein_base_provider_enabled": True,
        "training_base_model_dir": base,
        **overrides,
    }
    return ProviderRegistry(make_settings(tmp_path / "storage", **values))


def test_adapter_base_picks_its_exact_engine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry = _installed_registry(tmp_path, monkeypatch)

    assert registry.resolve_for_lora("flux2-klein-4b") is registry.klein
    assert registry.resolve_for_lora("flux2-klein-base-4b") is registry.klein_base
    assert "flux2-klein-base-4b" in registry.installed_model_ids
    # Auto and FAST never pick the LoRA-only engine.
    assert registry.resolve("auto") is registry.klein
    assert registry.resolve("fast") is registry.klein


def test_missing_lora_engine_falls_back_to_mock_only_when_enabled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with_mock = _installed_registry(tmp_path / "a", monkeypatch, klein_base_provider_enabled=False)
    assert with_mock.resolve_for_lora("flux2-klein-base-4b") is with_mock.mock

    without = _installed_registry(
        tmp_path / "b", monkeypatch, klein_base_provider_enabled=False, enable_mock_provider=False
    )
    with pytest.raises(AppError) as error:
        without.resolve_for_lora("flux2-klein-base-4b")
    assert error.value.status_code == 409


def test_unknown_adapter_base_has_no_engine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry = _installed_registry(tmp_path, monkeypatch)

    with pytest.raises(AppError) as error:
        registry.resolve_for_lora("flux3-image-klein")
    assert error.value.status_code == 409
