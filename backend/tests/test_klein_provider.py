"""Klein FAST provider tests with a fake mflux: no real ML, no real weights.

The provider imports mflux lazily inside the worker thread, so the tests inject fake modules
into `sys.modules` and point `klein_model_dir` at a marker file. This exercises our
orchestration (lazy load, progress, cancellation, error normalization, release), not the
model itself; the real engine was validated by the M4 benchmark (docs/research/benchmarks/).
"""

import asyncio
import io
import sys
import types
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, ClassVar

import pytest
from PIL import Image

from app.core.config import Settings
from app.domain.jobs import ErrorKind, GenerationParameters
from app.services.inference.base import Cancelled, EditRequest, ProviderError
from app.services.inference.klein import KleinProvider, output_size
from tests.images import image_bytes

# --------------------------------------------------------------------- fakes


@dataclass
class FakeCallbacks:
    """Mirror of mflux's CallbackRegistry dispatch surface used by the provider."""

    in_loop: list[Any]
    before_loop: list[Any]

    def register(self, callback: Any) -> None:
        if hasattr(callback, "call_in_loop"):
            self.in_loop.append(callback)
        if hasattr(callback, "call_before_loop"):
            self.before_loop.append(callback)


class FakeGeneratedImage:
    def __init__(self, image: Image.Image) -> None:
        self.image = image


class FakeFlux2KleinEdit:
    """Stands in for mflux's edit variant: records init args, runs the callback hooks."""

    instances: ClassVar[list["FakeFlux2KleinEdit"]] = []
    fail_with: ClassVar[Exception | None] = None

    def __init__(
        self,
        quantize: int | None = None,
        model_path: str | None = None,
        model_config: object = None,
        small_text_encoder: bool = False,
    ) -> None:
        self.quantize = quantize
        self.model_path = model_path
        self.model_config = model_config
        self.small_text_encoder = small_text_encoder
        self.callbacks = FakeCallbacks(in_loop=[], before_loop=[])
        self.last_call: dict[str, Any] = {}
        FakeFlux2KleinEdit.instances.append(self)

    def generate_image(
        self,
        seed: int,
        prompt: str,
        num_inference_steps: int = 4,
        height: int = 1024,
        width: int = 1024,
        guidance: float = 1.0,
        image_paths: list[str] | None = None,
    ) -> FakeGeneratedImage:
        self.last_call = dict(
            seed=seed,
            prompt=prompt,
            steps=num_inference_steps,
            height=height,
            width=width,
            guidance=guidance,
            image_paths=image_paths,
        )
        if FakeFlux2KleinEdit.fail_with is not None:
            raise FakeFlux2KleinEdit.fail_with
        config = types.SimpleNamespace(num_inference_steps=num_inference_steps)
        for callback in self.callbacks.in_loop:
            for step in range(num_inference_steps):
                callback.call_in_loop(
                    t=step, seed=seed, prompt=prompt, latents=None, config=config, time_steps=None
                )
        return FakeGeneratedImage(Image.new("RGB", (width, height), (200, 30, 30)))


class FakeMemorySaver:
    def __init__(self, model: Any = None, keep_transformer: bool = True, **_kwargs: Any) -> None:
        del model, keep_transformer
        self.peak_memory = 0

    def call_before_loop(self, **_kwargs: Any) -> None:
        pass

    def call_in_loop(self, **_kwargs: Any) -> None:
        pass


def _install_fake_mflux(monkeypatch: pytest.MonkeyPatch) -> None:
    """Registers fake mflux modules for the duration of the test and resets fake state."""

    def module(name: str) -> Any:
        fake = types.ModuleType(name)
        monkeypatch.setitem(sys.modules, name, fake)
        return fake

    root = module("mflux")
    models = module("mflux.models")
    common = module("mflux.models.common")
    config = module("mflux.models.common.config")
    callbacks = module("mflux.callbacks")
    instances = module("mflux.callbacks.instances")
    memory_saver = module("mflux.callbacks.instances.memory_saver")
    flux2 = module("mflux.models.flux2")
    variants = module("mflux.models.flux2.variants")

    root.models = models
    models.common = common
    models.flux2 = flux2
    common.config = config
    callbacks.instances = instances
    instances.memory_saver = memory_saver
    flux2.variants = variants

    class ModelConfig:
        @staticmethod
        def flux2_klein_4b() -> object:
            return "flux2-klein-4b-config"

    config.ModelConfig = ModelConfig
    memory_saver.MemorySaver = FakeMemorySaver
    variants.Flux2KleinEdit = FakeFlux2KleinEdit
    monkeypatch.setattr("app.services.inference.klein._ml_available", lambda: True)

    FakeFlux2KleinEdit.instances = []
    FakeFlux2KleinEdit.fail_with = None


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


class RecordingProgress:
    def __init__(self) -> None:
        self.loading: list[bool] = []
        self.steps: list[tuple[int, int]] = []
        self.on_step: Callable[[int, int], None] | None = None

    async def loading_model(self) -> None:
        self.loading.append(True)

    async def step(self, step: int, total_steps: int) -> None:
        self.steps.append((step, total_steps))
        if self.on_step is not None:
            self.on_step(step, total_steps)


def _run(coro: Any) -> Any:
    return asyncio.run(coro)


# ------------------------------------------------------------------- tests


def test_output_size_follows_input_aspect_with_klein_limits() -> None:
    assert output_size(1024, 1024) == (1024, 1024)
    assert output_size(1023, 1023) == (1024, 1024)  # snapped to a multiple of 16
    wide = output_size(8192, 4096)  # 33.5 MP input → capped at 4 MP
    assert max(wide) % 16 == 0
    assert wide[0] * wide[1] <= 4_000_000
    assert output_size(100, 100) == (96, 96)


def test_is_installed_requires_enabled_group_and_weights(tmp_path: Any) -> None:
    import app.services.inference.klein as klein_module

    monkey = pytest.MonkeyPatch()
    monkey.setattr(klein_module, "_ml_available", lambda: True)
    try:
        assert KleinProvider(_klein_settings(tmp_path)).is_installed is True
        assert (
            KleinProvider(_klein_settings(tmp_path, klein_provider_enabled=False)).is_installed
            is False
        )

        monkey.setattr(klein_module, "_ml_available", lambda: False)
        assert KleinProvider(_klein_settings(tmp_path)).is_installed is False
    finally:
        monkey.undo()


def test_edit_lazily_loads_reports_and_returns_png(tmp_path: Any) -> None:
    monkey = pytest.MonkeyPatch()
    _install_fake_mflux(monkey)
    try:
        provider = KleinProvider(_klein_settings(tmp_path, klein_quantize=4))
        progress = RecordingProgress()

        result = _run(provider.edit(_request(), progress, lambda: False))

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
    _install_fake_mflux(monkey)
    try:
        provider = KleinProvider(_klein_settings(tmp_path))
        _run(provider.edit(_request(), RecordingProgress(), lambda: False))
        _run(provider.edit(_request(), RecordingProgress(), lambda: False))

        variant = FakeFlux2KleinEdit.instances[0]
        assert len(FakeFlux2KleinEdit.instances) == 1  # loaded once, kept resident
        assert len(variant.callbacks.in_loop) == 2  # still one MemorySaver and one bridge
    finally:
        monkey.undo()


def test_missing_engine_is_not_installed(tmp_path: Any) -> None:
    provider = KleinProvider(_klein_settings(tmp_path, klein_provider_enabled=False))

    with pytest.raises(ProviderError) as error:
        _run(provider.edit(_request(), RecordingProgress(), lambda: False))

    assert error.value.kind is ErrorKind.NOT_INSTALLED


def test_wrong_step_count_is_invalid_input(tmp_path: Any) -> None:
    provider = KleinProvider(_klein_settings(tmp_path))

    with pytest.raises(ProviderError) as error:
        _run(provider.edit(_request(steps=28), RecordingProgress(), lambda: False))

    assert error.value.kind is ErrorKind.INVALID_INPUT


def test_cancel_between_steps_aborts(tmp_path: Any) -> None:
    monkey = pytest.MonkeyPatch()
    _install_fake_mflux(monkey)
    try:
        provider = KleinProvider(_klein_settings(tmp_path))
        progress = RecordingProgress()
        # Cancel as soon as the first step is reported.
        state = {"cancelled": False}
        progress.on_step = lambda step, _total: state.update(cancelled=True) if step == 1 else None

        with pytest.raises(Cancelled):
            _run(provider.edit(_request(), progress, lambda: state["cancelled"]))

        assert progress.steps == [(1, 4)]
    finally:
        monkey.undo()


def test_memory_failure_is_normalized_and_releases_the_model(tmp_path: Any) -> None:
    monkey = pytest.MonkeyPatch()
    _install_fake_mflux(monkey)
    FakeFlux2KleinEdit.fail_with = RuntimeError("unable to allocate 3 GB of memory")
    try:
        provider = KleinProvider(_klein_settings(tmp_path))

        with pytest.raises(ProviderError) as error:
            _run(provider.edit(_request(), RecordingProgress(), lambda: False))

        assert error.value.kind is ErrorKind.OUT_OF_MEMORY
        assert provider._model is None  # freed after the failure
    finally:
        monkey.undo()


def test_generic_failure_is_inference(tmp_path: Any) -> None:
    monkey = pytest.MonkeyPatch()
    _install_fake_mflux(monkey)
    FakeFlux2KleinEdit.fail_with = RuntimeError("scheduler exploded")
    try:
        provider = KleinProvider(_klein_settings(tmp_path))

        with pytest.raises(ProviderError) as error:
            _run(provider.edit(_request(), RecordingProgress(), lambda: False))

        assert error.value.kind is ErrorKind.INFERENCE
    finally:
        monkey.undo()


def test_release_frees_the_model(tmp_path: Any) -> None:
    monkey = pytest.MonkeyPatch()
    _install_fake_mflux(monkey)
    try:
        provider = KleinProvider(_klein_settings(tmp_path))
        _run(provider.edit(_request(), RecordingProgress(), lambda: False))
        assert provider._model is not None

        _run(provider.release())

        assert provider._model is None
    finally:
        monkey.undo()
