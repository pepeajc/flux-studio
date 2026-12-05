"""Provider selection: FAST/auto pick Klein when installed, then fall back; QUALITY errors."""

import asyncio
import sys
from pathlib import Path
from types import ModuleType

import pytest

from app.core.errors import AppError
from app.domain.jobs import ErrorKind, GenerationParameters
from app.services.inference.base import EditRequest, ProviderError
from app.services.inference.klein import KleinProvider
from app.services.inference.registry import ProviderRegistry
from tests.conftest import make_settings
from tests.images import image_bytes


def _fake_weights(tmp_path: Path) -> Path:
    weights = tmp_path / "weights"
    weights.mkdir(exist_ok=True)
    (weights / "flux-2-klein-4b.safetensors").write_bytes(b"fake")
    return weights


def _ml_available(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.services.inference.klein as klein_module

    monkeypatch.setattr(klein_module, "_ml_available", lambda: True)


def test_fast_and_auto_use_klein_when_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ml_available(monkeypatch)
    settings = make_settings(
        tmp_path / "storage",
        klein_provider_enabled=True,
        klein_model_dir=_fake_weights(tmp_path),
    )
    registry = ProviderRegistry(settings)

    assert registry.resolve("fast") is registry.klein
    assert registry.resolve("auto") is registry.klein
    assert registry.installed_model_ids == frozenset({"flux2-klein-4b"})


def test_fast_falls_back_to_the_simulated_engine(tmp_path: Path) -> None:
    registry = ProviderRegistry(make_settings(tmp_path / "storage"))

    assert registry.resolve("fast") is registry.mock
    assert registry.installed_model_ids == frozenset()


def test_quality_has_no_engine_yet(tmp_path: Path) -> None:
    registry = ProviderRegistry(make_settings(tmp_path / "storage"))

    with pytest.raises(AppError) as error:
        registry.resolve("quality")

    assert error.value.kind == "not_installed"
    assert error.value.status_code == 409


def test_without_any_engine_everything_is_refused(tmp_path: Path) -> None:
    settings = make_settings(
        tmp_path / "storage", enable_mock_provider=False, klein_provider_enabled=False
    )
    registry = ProviderRegistry(settings)

    with pytest.raises(AppError) as error:
        registry.resolve("auto")

    assert error.value.kind == "not_installed"


def test_import_error_inside_load_reports_not_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If the ml group disappears between `is_installed` and the lazy import, it is not a crash."""
    import app.services.inference.klein as klein_module

    monkeypatch.setattr(klein_module, "_ml_available", lambda: True)
    weights = _fake_weights(tmp_path)

    missing = ModuleType("mflux")  # bare stub: every mflux.* import fails inside the load
    monkeypatch.setitem(sys.modules, "mflux", missing)

    provider = KleinProvider(
        make_settings(tmp_path / "storage", klein_provider_enabled=True, klein_model_dir=weights)
    )

    with pytest.raises(ProviderError) as error:
        asyncio.run(provider.edit(_request(), _NullProgress(), lambda: False))

    assert error.value.kind is ErrorKind.NOT_INSTALLED


def _request() -> EditRequest:
    return EditRequest(
        image=image_bytes(),
        prompt="cambia el fondo",
        parameters=GenerationParameters(seed=None, steps=4, guidance=1.0),
        seed=1,
    )


class _NullProgress:
    """ProgressReporter without recording, enough for the not-installed path."""

    async def loading_model(self) -> None: ...

    async def step(self, step: int, total_steps: int) -> None: ...
