"""Klein FAST provider tests with a fake mflux (see tests/fake_mflux.py)."""

import io
from typing import Any

import pytest
from PIL import Image

from app.core.config import Settings
from app.domain.jobs import ErrorKind, GenerationParameters
from app.services.inference.base import Cancelled, EditRequest, ProviderError
from app.services.inference.klein import KleinProvider, output_size
from tests.fake_mflux import FakeFlux2KleinEdit, RecordingProgress, install_fake_mflux, run
from tests.images import image_bytes

# ------------------------------------------------------------------ fixtures


def _klein_settings(tmp_path: Any, **overrides: Any) -> Settings:
    weights = tmp_path / "weights"
    weights.mkdir(exist_ok=True)
    (weights / "flux-2-klein-4b.safetensors").write_bytes(b"fake")
    values: dict[str, Any] = {
        "klein_provider_enabled": True,
        "klein_model_dir": weights,
        **overrides,
    }
    return Settings(
        _env_file=None,
        environment="test",
        storage_dir=tmp_path / "storage",
        **values,
    )


def _request(steps: int = 4) -> EditRequest:
    return EditRequest(
        image=image_bytes(),
        prompt="cambia el fondo",
        parameters=GenerationParameters(seed=None, steps=steps, guidance=3.5),
        seed=42,
    )


# ------------------------------------------------------------------- tests


def test_output_size_follows_input_aspect_with_klein_limits() -> None:
    assert output_size(1024, 1024) == (1024, 1024)
    assert output_size(1023, 1023) == (1024, 1024)  # snapped to a multiple of 16
    wide = output_size(8192, 4096)  # 33.5 MP input → capped at 4 MP
    assert max(wide) % 16 == 0
    assert wide[0] * wide[1] <= 4_000_000
    assert output_size(100, 100) == (96, 96)


def test_is_installed_requires_enabled_group_and_weights(tmp_path: Any) -> None:
    import app.services.inference.mflux_engine as engine_module

    monkey = pytest.MonkeyPatch()
    monkey.setattr(engine_module, "ml_available", lambda: True)
    try:
        assert KleinProvider(_klein_settings(tmp_path)).is_installed is True
        assert (
            KleinProvider(_klein_settings(tmp_path, klein_provider_enabled=False)).is_installed
            is False
        )

        monkey.setattr(engine_module, "ml_available", lambda: False)
        assert KleinProvider(_klein_settings(tmp_path)).is_installed is False
    finally:
        monkey.undo()


def test_edit_lazily_loads_reports_and_returns_png(tmp_path: Any) -> None:
    monkey = pytest.MonkeyPatch()
    install_fake_mflux(monkey)
    try:
        provider = KleinProvider(_klein_settings(tmp_path, klein_quantize=4))
        progress = RecordingProgress()

        result = run(provider.edit(_request(), progress, lambda: False))

        assert len(FakeFlux2KleinEdit.instances) == 1
        variant = FakeFlux2KleinEdit.instances[0]
        assert len(variant.callbacks.in_loop) == 2  # MemorySaver + step bridge
        assert variant.quantize == 4
        assert variant.model_path is not None and variant.model_path.endswith("weights")
        reference = variant.last_call["image_paths"][0]
        assert variant.last_call == dict(
            seed=42,
            prompt="cambia el fondo",
            steps=4,
            height=192,
            width=320,
            guidance=1.0,
            image_paths=[reference],
        )
        assert progress.loading == [True]
        assert progress.steps == [(1, 4), (2, 4), (3, 4), (4, 4)]

        out = Image.open(io.BytesIO(result.image_png))
        assert (result.width, result.height) == (320, 192)
        assert out.size == (320, 192)
        assert out.format == "PNG"
    finally:
        monkey.undo()


def test_edit_is_a_second_time_without_reload(tmp_path: Any) -> None:
    monkey = pytest.MonkeyPatch()
    install_fake_mflux(monkey)
    try:
        provider = KleinProvider(_klein_settings(tmp_path))
        run(provider.edit(_request(), RecordingProgress(), lambda: False))
        run(provider.edit(_request(), RecordingProgress(), lambda: False))

        variant = FakeFlux2KleinEdit.instances[0]
        assert len(FakeFlux2KleinEdit.instances) == 1  # loaded once, kept resident
        assert len(variant.callbacks.in_loop) == 2  # still one MemorySaver and one bridge
    finally:
        monkey.undo()


def test_missing_engine_is_not_installed(tmp_path: Any) -> None:
    provider = KleinProvider(_klein_settings(tmp_path, klein_provider_enabled=False))

    with pytest.raises(ProviderError) as error:
        run(provider.edit(_request(), RecordingProgress(), lambda: False))

    assert error.value.kind is ErrorKind.NOT_INSTALLED


def test_wrong_step_count_is_invalid_input(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    # The ml group is optional: these tests use fake weights, not a real mflux install.
    monkeypatch.setattr("app.services.inference.mflux_engine.ml_available", lambda: True)
    provider = KleinProvider(_klein_settings(tmp_path))

    with pytest.raises(ProviderError) as error:
        run(provider.edit(_request(steps=28), RecordingProgress(), lambda: False))

    assert error.value.kind is ErrorKind.INVALID_INPUT


def test_cancel_between_steps_aborts(tmp_path: Any) -> None:
    monkey = pytest.MonkeyPatch()
    install_fake_mflux(monkey)
    try:
        provider = KleinProvider(_klein_settings(tmp_path))
        progress = RecordingProgress()
        # Cancel as soon as the first step is reported.
        state = {"cancelled": False}
        progress.on_step = lambda step, _total: state.update(cancelled=True) if step == 1 else None

        with pytest.raises(Cancelled):
            run(provider.edit(_request(), progress, lambda: state["cancelled"]))

        assert progress.steps == [(1, 4)]
    finally:
        monkey.undo()


def test_memory_failure_is_normalized_and_releases_the_model(tmp_path: Any) -> None:
    monkey = pytest.MonkeyPatch()
    install_fake_mflux(monkey)
    FakeFlux2KleinEdit.fail_with = RuntimeError("unable to allocate 3 GB of memory")
    try:
        provider = KleinProvider(_klein_settings(tmp_path))

        with pytest.raises(ProviderError) as error:
            run(provider.edit(_request(), RecordingProgress(), lambda: False))

        assert error.value.kind is ErrorKind.OUT_OF_MEMORY
        assert provider._model is None  # freed after the failure
    finally:
        monkey.undo()


def test_generic_failure_is_inference(tmp_path: Any) -> None:
    monkey = pytest.MonkeyPatch()
    install_fake_mflux(monkey)
    FakeFlux2KleinEdit.fail_with = RuntimeError("scheduler exploded")
    try:
        provider = KleinProvider(_klein_settings(tmp_path))

        with pytest.raises(ProviderError) as error:
            run(provider.edit(_request(), RecordingProgress(), lambda: False))

        assert error.value.kind is ErrorKind.INFERENCE
    finally:
        monkey.undo()


def test_release_frees_the_model(tmp_path: Any) -> None:
    monkey = pytest.MonkeyPatch()
    install_fake_mflux(monkey)
    try:
        provider = KleinProvider(_klein_settings(tmp_path))
        run(provider.edit(_request(), RecordingProgress(), lambda: False))
        assert provider._model is not None

        run(provider.release())

        assert provider._model is None
    finally:
        monkey.undo()
