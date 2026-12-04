from fastapi.testclient import TestClient

from app.domain.models import Verification
from app.services.models.registry import list_model_definitions


def test_list_models_returns_registry_with_runtime(client: TestClient) -> None:
    response = client.get("/api/v1/models")

    assert response.status_code == 200
    models = response.json()["models"]
    assert [m["id"] for m in models] == ["flux1-kontext-dev", "flux2-klein-4b"]
    assert {m["profile"] for m in models} == {"quality", "fast"}
    assert all(m["runtime"]["status"] == "not_installed" for m in models)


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
