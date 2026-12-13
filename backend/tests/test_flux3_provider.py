"""FLUX 3 Image Klein QUALITY provider tests with a fake mflux (see tests/fake_mflux.py)."""

import io
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from app.core.config import Settings
from app.domain.jobs import ErrorKind, GenerationParameters
from app.services.inference.base import Cancelled, EditRequest, ProviderError
from app.services.inference.flux3 import Flux3KleinProvider, output_size
from tests.fake_mflux import FakeFlux3KleinEdit, RecordingProgress, install_fake_mflux, run
from tests.images import image_bytes


def _settings(tmp_path: Path, **overrides: Any) -> Settings:
    weights = tmp_path / "weights"
    (weights / "transformer").mkdir(parents=True, exist_ok=True)
    (weights / "transformer" / "0.safetensors").write_bytes(b"fake")
    values: dict[str, Any] = {
        "flux3_provider_enabled": True,
        "flux3_model_dir": weights,
        **overrides,
    }
    return Settings(_env_file=None, environment="test", storage_dir=tmp_path / "storage", **values)


def _request(steps: int = 16, size: tuple[int, int] = (320, 200)) -> EditRequest:
    return EditRequest(
        image=image_bytes(size=size),
        prompt="añade una bufanda roja",
        parameters=GenerationParameters(seed=None, steps=steps, guidance=3.5),
        seed=7,
    )


def test_output_size_is_capped_at_the_measured_megapixel() -> None:
    assert output_size(1024, 1024) == (1024, 1024)
    assert output_size(320, 200) == (320, 192)  # snapped to multiples of 16
    big = output_size(4000, 3000)
    assert big[0] * big[1] <= 1024 * 1024
    assert big[0] % 16 == 0 and big[1] % 16 == 0
    assert abs(big[0] / big[1] - 4 / 3) < 0.02


def test_edit_loads_prequantized_weights_and_reports_16_steps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_fake_mflux(monkeypatch)
    provider = Flux3KleinProvider(_settings(tmp_path))
    progress = RecordingProgress()

    result = run(provider.edit(_request(), progress, lambda: False))

    variant = FakeFlux3KleinEdit.instances[0]
    assert variant.quantize is None  # q4 already baked into the weights
    assert variant.model_config == "flux3-image-klein-config"
    assert variant.last_call["steps"] == 16
    assert variant.last_call["guidance"] is None  # never sent to the distilled checkpoint
    assert (variant.last_call["width"], variant.last_call["height"]) == (320, 192)
    assert progress.steps[-1] == (16, 16) and len(progress.steps) == 16
    assert Image.open(io.BytesIO(result.image_png)).size == (320, 192)


def test_large_reference_is_resized_to_the_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """mflux would encode it at up to 4 MP; we keep it at the benchmarked output size."""
    install_fake_mflux(monkeypatch)
    provider = Flux3KleinProvider(_settings(tmp_path))

    run(provider.edit(_request(size=(2048, 2048)), RecordingProgress(), lambda: False))

    variant = FakeFlux3KleinEdit.instances[0]
    assert variant.reference_size == (1024, 1024)
    assert (variant.last_call["width"], variant.last_call["height"]) == (1024, 1024)


def test_resident_model_drops_prompt_embeddings_after_each_edit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_fake_mflux(monkeypatch)
    provider = Flux3KleinProvider(_settings(tmp_path))

    run(provider.edit(_request(), RecordingProgress(), lambda: False))
    run(provider.edit(_request(), RecordingProgress(), lambda: False))

    assert len(FakeFlux3KleinEdit.instances) == 1  # loaded once, kept resident
    assert FakeFlux3KleinEdit.instances[0].prompt_cache == {}


def test_wrong_step_count_is_invalid_input(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # The ml group is optional: these tests use fake weights, not a real mflux install.
    monkeypatch.setattr("app.services.inference.mflux_engine.ml_available", lambda: True)
    provider = Flux3KleinProvider(_settings(tmp_path))

    with pytest.raises(ProviderError) as error:
        run(provider.edit(_request(steps=4), RecordingProgress(), lambda: False))

    assert error.value.kind is ErrorKind.INVALID_INPUT


def test_missing_weights_is_not_installed(tmp_path: Path) -> None:
    provider = Flux3KleinProvider(_settings(tmp_path, flux3_model_dir=tmp_path / "nothing"))

    with pytest.raises(ProviderError) as error:
        run(provider.edit(_request(), RecordingProgress(), lambda: False))

    assert error.value.kind is ErrorKind.NOT_INSTALLED
    assert "QUALITY" in error.value.message


def test_cancel_between_steps_aborts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install_fake_mflux(monkeypatch)
    provider = Flux3KleinProvider(_settings(tmp_path))
    progress = RecordingProgress()
    state = {"cancelled": False}
    progress.on_step = lambda step, _total: state.update(cancelled=True) if step == 3 else None

    with pytest.raises(Cancelled):
        run(provider.edit(_request(), progress, lambda: state["cancelled"]))

    assert [step for step, _ in progress.steps] == [1, 2, 3]


def test_memory_failure_releases_the_model(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install_fake_mflux(monkeypatch)
    FakeFlux3KleinEdit.fail_with = RuntimeError("[metal] failed to allocate buffer: out of memory")
    provider = Flux3KleinProvider(_settings(tmp_path))

    with pytest.raises(ProviderError) as error:
        run(provider.edit(_request(), RecordingProgress(), lambda: False))

    assert error.value.kind is ErrorKind.OUT_OF_MEMORY
    assert not provider.is_loaded
