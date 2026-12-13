from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.domain.models import Verification
from app.main import create_app
from app.services.models.registry import list_model_definitions
from tests.conftest import make_settings


def klein_from(client: TestClient) -> dict[str, Any]:
    models = client.get("/api/v1/models").json()["models"]
    return next(m for m in models if m["id"] == "flux2-klein-4b")


def test_list_models_returns_registry_with_runtime(client: TestClient) -> None:
    response = client.get("/api/v1/models")

    assert response.status_code == 200
    models = response.json()["models"]
    assert [m["id"] for m in models] == [
        "flux3-image-klein",
        "flux2-klein-4b",
        "flux2-klein-4b-cloudflare",
        "flux2-klein-base-4b",
        "qwen-image-edit-2511-angles",
    ]
    assert {m["profile"] for m in models} == {"quality", "fast", "training", "angles"}
    assert all(m["runtime"]["status"] == "not_installed" for m in models)


def test_cloud_model_is_marked_as_remote(client: TestClient) -> None:
    models = client.get("/api/v1/models").json()["models"]
    cloud = next(m for m in models if m["id"] == "flux2-klein-4b-cloudflare")

    assert cloud["cloud"] is True
    assert cloud["profile"] == "fast"
    assert cloud["license"] == "BFL Terms of Service"
    assert cloud["runtime"]["status"] == "not_installed"
    assert cloud["runtime"]["detail"] is not None
    assert "Cloudflare" in cloud["runtime"]["detail"]


def test_klein_definition_is_verified(client: TestClient) -> None:
    klein = klein_from(client)

    assert klein["verification"] == "verified"
    assert klein["license"] == "Apache-2.0"
    assert klein["variant"] is not None
    assert klein["source"] == "black-forest-labs/FLUX.2-klein-4B (Hugging Face)"
    assert klein["estimated_memory_bytes"] == 10_330_000_000


def test_klein_publishes_engine_spec(client: TestClient) -> None:
    """B-02: the backend publishes what this engine accepts (B-01 values from the benchmark)."""
    spec = klein_from(client)["engine_spec"]

    parameters = {p["key"]: p for p in spec["parameters"]}
    assert parameters["steps"] == {
        "key": "steps",
        "min": 4,
        "max": 4,
        "default": 4,
        "step": 1,
        "adjustable": False,
    }
    assert parameters["guidance"]["adjustable"] is False
    assert parameters["guidance"]["default"] == 1.0
    assert spec["max_prompt_tokens"] == 256
    assert spec["max_megapixels"] == 4.0
    assert spec["dimension_multiple"] == 16


def test_flux3_is_the_verified_quality_engine(client: TestClient) -> None:
    models = client.get("/api/v1/models").json()["models"]
    flux3 = next(m for m in models if m["id"] == "flux3-image-klein")

    assert flux3["profile"] == "quality"
    assert flux3["verification"] == "verified"
    assert flux3["license"] == "FLUX Kommunity License v1.0"
    assert flux3["estimated_memory_bytes"] == 7_830_000_000
    spec = flux3["engine_spec"]
    assert spec["parameters"] == [
        {"key": "steps", "min": 16, "max": 16, "default": 16, "step": 1, "adjustable": False}
    ]  # no guidance: the distilled checkpoint has none
    assert spec["max_megapixels"] == 1.05
    assert spec["dimension_multiple"] == 16
    assert spec["max_prompt_tokens"] == 4096


def test_unverified_models_have_no_engine_spec(client: TestClient) -> None:
    models = client.get("/api/v1/models").json()["models"]

    for model in models:
        if model["verification"] == "unverified":
            assert model["engine_spec"] is None, model["id"]


def test_klein_is_available_when_weights_and_dependencies_exist(tmp_path: Path) -> None:
    import app.services.inference.mflux_engine as engine_module

    weights = tmp_path / "weights"
    weights.mkdir()
    (weights / "flux-2-klein-4b.safetensors").write_bytes(b"fake")
    settings: Settings = make_settings(
        tmp_path / "storage",
        klein_provider_enabled=True,
        klein_model_dir=weights,
    )

    original = engine_module.ml_available
    engine_module.ml_available = lambda: True
    try:
        with TestClient(create_app(settings)) as client:
            payload = client.get("/api/v1/models").json()["models"]
    finally:
        engine_module.ml_available = original

    klein = next(m for m in payload if m["id"] == "flux2-klein-4b")
    flux3 = next(m for m in payload if m["id"] == "flux3-image-klein")

    assert klein["runtime"]["status"] == "available"
    assert flux3["runtime"]["status"] == "not_installed"  # disabled in these settings


def test_model_ids_are_unique() -> None:
    ids = [d.id for d in list_model_definitions()]

    assert len(ids) == len(set(ids))


def test_unverified_models_do_not_claim_unverified_facts() -> None:
    """Planning candidates must not ship guessed licenses, sources or memory figures."""
    for definition in list_model_definitions():
        if definition.verification is Verification.UNVERIFIED:
            assert definition.license is None, definition.id
            assert definition.source is None, definition.id
            assert definition.estimated_memory_bytes is None, definition.id
            assert definition.engine_spec is None, definition.id


def test_angles_engine_is_verified_with_its_fixed_recipe(client: TestClient) -> None:
    """ADR 0013: the measured recipe (8 Lightning steps, guidance 1.0) is published as fixed."""
    models = client.get("/api/v1/models").json()["models"]
    angles = next(m for m in models if m["id"] == "qwen-image-edit-2511-angles")

    assert angles["profile"] == "angles"
    assert angles["verification"] == "verified"
    assert angles["license"] == "Apache-2.0"
    assert angles["estimated_memory_bytes"] == 29_600_000_000
    assert "Qwen-Image-Edit-2511" in angles["runtime"]["detail"]
    parameters = {p["key"]: p for p in angles["engine_spec"]["parameters"]}
    assert (parameters["steps"]["default"], parameters["steps"]["adjustable"]) == (8, False)
    assert (parameters["guidance"]["default"], parameters["guidance"]["adjustable"]) == (1.0, False)
