"""Provider selection (plan §2, Auto policy): explicit choices never swap engines; Auto prefers
QUALITY when it fits in memory and falls back to FAST; real engines never share memory."""

import asyncio
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from app.core.errors import AppError
from app.domain.jobs import ErrorKind, GenerationParameters
from app.services.inference.base import EditRequest, ProviderError
from app.services.inference.klein import KleinProvider
from app.services.inference.registry import ProviderRegistry
from tests.conftest import make_settings
from tests.fake_mflux import (
    FakeFlux2KleinEdit,
    FakeFlux3KleinEdit,
    RecordingProgress,
    install_fake_mflux,
)
from tests.images import image_bytes

GB = 10**9


def _klein_weights(tmp_path: Path) -> Path:
    weights = tmp_path / "klein"
    weights.mkdir(exist_ok=True)
    (weights / "flux-2-klein-4b.safetensors").write_bytes(b"fake")
    return weights


def _flux3_weights(tmp_path: Path) -> Path:
    weights = tmp_path / "flux3"
    (weights / "transformer").mkdir(parents=True, exist_ok=True)
    (weights / "transformer" / "0.safetensors").write_bytes(b"fake")
    return weights


def _ml_available(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.services.inference.mflux_engine as engine_module

    monkeypatch.setattr(engine_module, "ml_available", lambda: True)


def _registry(
    tmp_path: Path, *, klein: bool = True, flux3: bool = True, free_bytes: int = 16 * GB
) -> ProviderRegistry:
    overrides: dict[str, Any] = {}
    if klein:
        overrides |= {"klein_provider_enabled": True, "klein_model_dir": _klein_weights(tmp_path)}
    if flux3:
        overrides |= {"flux3_provider_enabled": True, "flux3_model_dir": _flux3_weights(tmp_path)}
    settings = make_settings(tmp_path / "storage", **overrides)
    return ProviderRegistry(settings, memory_probe=lambda: free_bytes)


def test_explicit_preferences_pick_their_engine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ml_available(monkeypatch)
    registry = _registry(tmp_path)

    assert registry.resolve("quality") is registry.flux3
    assert registry.resolve("fast") is registry.klein
    assert registry.installed_model_ids == frozenset({"flux3-image-klein", "flux2-klein-4b"})


def test_auto_prefers_quality_when_it_fits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _ml_available(monkeypatch)

    assert _registry(tmp_path, free_bytes=8 * GB).resolve("auto").id == "flux3-image-klein"


def test_auto_falls_back_to_fast_without_memory_for_quality(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ml_available(monkeypatch)
    registry = _registry(tmp_path, free_bytes=4 * GB)

    assert registry.resolve("auto") is registry.klein
    assert registry.resolve("quality") is registry.flux3  # explicit choice is still honoured


def test_auto_counts_the_memory_that_releasing_fast_gives_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ml_available(monkeypatch)
    install_fake_mflux(monkeypatch)
    registry = _registry(tmp_path, free_bytes=2 * GB)
    asyncio.run(registry.klein.edit(_request(steps=4), RecordingProgress(), lambda: False))
    assert registry.klein.is_loaded

    # 2 GB free + ~10 GB held by the resident FAST engine covers QUALITY's ~7.8 GB.
    assert registry.resolve("auto") is registry.flux3


def test_auto_uses_fast_when_quality_is_not_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ml_available(monkeypatch)
    registry = _registry(tmp_path, flux3=False)

    assert registry.resolve("auto") is registry.klein


def test_loading_one_engine_releases_the_other(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ml_available(monkeypatch)
    install_fake_mflux(monkeypatch)
    registry = _registry(tmp_path)

    asyncio.run(registry.klein.edit(_request(steps=4), RecordingProgress(), lambda: False))
    assert registry.klein.is_loaded

    asyncio.run(registry.flux3.edit(_request(steps=16), RecordingProgress(), lambda: False))
    assert registry.flux3.is_loaded
    assert not registry.klein.is_loaded

    asyncio.run(registry.klein.edit(_request(steps=4), RecordingProgress(), lambda: False))
    assert registry.klein.is_loaded
    assert not registry.flux3.is_loaded


def test_every_engine_loads_and_runs_on_the_single_mlx_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression: MLX streams are per thread ("There is no Stream(cpu, N) in current thread")."""
    _ml_available(monkeypatch)
    install_fake_mflux(monkeypatch)
    registry = _registry(tmp_path)

    async def scenario() -> None:
        for _ in range(2):
            # Like the server (SQLite, disk): other work grows the default pool, so work sent
            # there would land on any of several idle threads.
            await asyncio.gather(*(asyncio.to_thread(time.sleep, 0.01) for _ in range(8)))
            await registry.klein.edit(_request(steps=4), RecordingProgress(), lambda: False)
            await registry.flux3.edit(_request(steps=16), RecordingProgress(), lambda: False)
        await registry.release_all()

    asyncio.run(scenario())

    thread_sets = [v.threads for v in FakeFlux2KleinEdit.instances] + [
        v.threads for v in FakeFlux3KleinEdit.instances
    ]
    assert len(thread_sets) == 4  # each swap reloads
    threads: set[int] = set().union(*thread_sets)
    assert len(threads) == 1


def test_fast_falls_back_to_the_simulated_engine(tmp_path: Path) -> None:
    registry = ProviderRegistry(make_settings(tmp_path / "storage"))

    assert registry.resolve("fast") is registry.mock
    assert registry.resolve("auto") is registry.mock
    assert registry.installed_model_ids == frozenset()


def test_quality_without_engine_is_refused(tmp_path: Path) -> None:
    """The simulated engine never stands in for an explicit QUALITY choice."""
    registry = ProviderRegistry(make_settings(tmp_path / "storage"))

    with pytest.raises(AppError) as error:
        registry.resolve("quality")

    assert error.value.kind == "not_installed"
    assert error.value.status_code == 409


def test_without_any_engine_everything_is_refused(tmp_path: Path) -> None:
    settings = make_settings(tmp_path / "storage", enable_mock_provider=False)
    registry = ProviderRegistry(settings)

    with pytest.raises(AppError) as error:
        registry.resolve("auto")

    assert error.value.kind == "not_installed"


def test_import_error_inside_load_reports_not_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If the ml group disappears between `is_installed` and the lazy import, it is not a crash."""
    _ml_available(monkeypatch)
    missing = ModuleType("mflux")  # bare stub: every mflux.* import fails inside the load
    monkeypatch.setitem(sys.modules, "mflux", missing)

    provider = KleinProvider(
        make_settings(
            tmp_path / "storage",
            klein_provider_enabled=True,
            klein_model_dir=_klein_weights(tmp_path),
        )
    )

    with pytest.raises(ProviderError) as error:
        asyncio.run(provider.edit(_request(steps=4), RecordingProgress(), lambda: False))

    assert error.value.kind is ErrorKind.NOT_INSTALLED


def _request(steps: int) -> EditRequest:
    return EditRequest(
        image=image_bytes(),
        prompt="cambia el fondo",
        parameters=GenerationParameters(seed=None, steps=steps, guidance=1.0),
        seed=1,
    )
