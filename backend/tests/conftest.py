from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def make_settings(storage_dir: Path, **overrides: object) -> Settings:
    """Test settings: isolated storage, instant mock engine, no local backend/.env."""
    values: dict[str, object] = {
        "environment": "test",
        "storage_dir": storage_dir,
        # Matchup logos live outside Git; tests use their own empty folder.
        "pronostico_logos_dir": storage_dir.parent / "pronostico_logos",
        "enable_mock_provider": True,
        "mock_delay_scale": 0.0,
        # Tests never touch the real engines: no ml imports, no weight checks.
        "klein_provider_enabled": False,
        "flux3_provider_enabled": False,
        "klein_base_provider_enabled": False,
        "qwen_angles_provider_enabled": False,
        # Never call Cloudflare from the test suite.
        "cloudflare_provider_enabled": False,
        "cloudflare_account_id": "",
        "cloudflare_api_token": "",
        # Never spawn caffeinate from the test suite.
        "prevent_sleep": False,
        **overrides,
    }
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return make_settings(tmp_path / "storage")


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    """API client with the lifespan running (database migrated, job worker started)."""
    with TestClient(create_app(settings)) as test_client:
        yield test_client
