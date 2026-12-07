"""LoRA adapters on the mflux engines (phase 6, ADR 0011), with a fake mflux."""

from pathlib import Path

import pytest

from app.core.config import Settings
from app.domain.jobs import ErrorKind, GenerationParameters
from app.services.inference.base import EditRequest, LoraSpec, ProviderError
from app.services.inference.flux3 import Flux3KleinProvider
from app.services.inference.klein import KleinProvider
from app.services.inference.klein_base import KleinBaseProvider
from tests.fake_mflux import FakeFlux2KleinEdit, RecordingProgress, install_fake_mflux, run
from tests.images import image_bytes


def _settings(tmp_path: Path) -> Settings:
    klein = tmp_path / "klein"
    klein.mkdir(exist_ok=True)
    (klein / "flux-2-klein-4b.safetensors").write_bytes(b"fake")
    base = tmp_path / "base"
    base.mkdir(exist_ok=True)
    (base / "flux-2-klein-base-4b.safetensors").write_bytes(b"fake")
    flux3 = tmp_path / "flux3"
    (flux3 / "transformer").mkdir(parents=True, exist_ok=True)
    (flux3 / "transformer" / "0.safetensors").write_bytes(b"fake")
    return Settings(
        _env_file=None,
        environment="test",
        storage_dir=tmp_path / "storage",
        klein_provider_enabled=True,
        klein_model_dir=klein,
        klein_base_provider_enabled=True,
        training_base_model_dir=base,
        flux3_provider_enabled=True,
        flux3_model_dir=flux3,
    )


def _adapter(tmp_path: Path, name: str = "a.safetensors", scale: float = 1.0) -> LoraSpec:
    path = tmp_path / name
    path.write_bytes(b"adapter")
    return LoraSpec(path=path, scale=scale)


def _request(
    lora: LoraSpec | None, steps: int = 4, guidance: float = 1.0, size: tuple[int, int] = (320, 192)
) -> EditRequest:
    return EditRequest(
        image=image_bytes(size=size),
        prompt="estilo acuarela",
        parameters=GenerationParameters(seed=None, steps=steps, guidance=guidance),
        seed=7,
        lora=lora,
    )


@pytest.fixture
def fake_mflux(monkeypatch: pytest.MonkeyPatch) -> None:
    install_fake_mflux(monkeypatch)


@pytest.mark.usefixtures("fake_mflux")
def test_fast_bakes_the_adapter_at_load(tmp_path: Path) -> None:
    provider = KleinProvider(_settings(tmp_path))
    lora = _adapter(tmp_path, scale=0.8)

    run(provider.edit(_request(lora), RecordingProgress(), lambda: False))

    variant = FakeFlux2KleinEdit.instances[0]
    assert variant.lora_paths == [str(lora.path)]
    assert variant.lora_scales == [0.8]


@pytest.mark.usefixtures("fake_mflux")
def test_changing_the_adapter_reloads_and_same_adapter_does_not(tmp_path: Path) -> None:
    provider = KleinProvider(_settings(tmp_path))
    first = _adapter(tmp_path, "a.safetensors")
    second = _adapter(tmp_path, "b.safetensors")

    run(provider.edit(_request(first), RecordingProgress(), lambda: False))
    run(provider.edit(_request(first), RecordingProgress(), lambda: False))
    assert len(FakeFlux2KleinEdit.instances) == 1  # same adapter: stays resident

    run(provider.edit(_request(second), RecordingProgress(), lambda: False))
    run(provider.edit(_request(LoraSpec(second.path, 0.5)), RecordingProgress(), lambda: False))
    run(provider.edit(_request(None), RecordingProgress(), lambda: False))

    loads = [(v.lora_paths, v.lora_scales) for v in FakeFlux2KleinEdit.instances]
    assert loads == [
        ([str(first.path)], [1.0]),
        ([str(second.path)], [1.0]),
        ([str(second.path)], [0.5]),
        (None, None),  # a plain edit must not keep the baked adapter
    ]


@pytest.mark.usefixtures("fake_mflux")
def test_klein_base_runs_the_requested_steps_and_guidance(tmp_path: Path) -> None:
    provider = KleinBaseProvider(_settings(tmp_path))
    lora = _adapter(tmp_path)

    result = run(
        provider.edit(
            _request(lora, steps=20, guidance=1.5, size=(2048, 1024)),
            RecordingProgress(),
            lambda: False,
        )
    )

    variant = FakeFlux2KleinEdit.instances[0]
    assert variant.model_config == "flux2-klein-base-4b-config"
    assert variant.quantize == 4
    assert variant.small_text_encoder is False  # the small one breaks the base's edits
    assert variant.model_path is not None and variant.model_path.endswith("base")
    assert variant.lora_paths == [str(lora.path)]
    assert variant.last_call["steps"] == 20
    assert variant.last_call["guidance"] == 1.5
    assert result.width * result.height <= 1024 * 1024  # capped at the 1 MP limit


@pytest.mark.usefixtures("fake_mflux")
@pytest.mark.parametrize(("steps", "guidance"), [(51, 1.0), (0, 1.0), (50, 0.5), (50, 4.5)])
def test_klein_base_rejects_out_of_range_parameters(
    tmp_path: Path, steps: int, guidance: float
) -> None:
    provider = KleinBaseProvider(_settings(tmp_path))

    with pytest.raises(ProviderError) as error:
        run(
            provider.edit(
                _request(_adapter(tmp_path), steps=steps, guidance=guidance),
                RecordingProgress(),
                lambda: False,
            )
        )
    assert error.value.kind == ErrorKind.INVALID_INPUT


@pytest.mark.usefixtures("fake_mflux")
def test_quality_refuses_adapters(tmp_path: Path) -> None:
    provider = Flux3KleinProvider(_settings(tmp_path))

    with pytest.raises(ProviderError) as error:
        run(
            provider.edit(
                _request(_adapter(tmp_path), steps=16), RecordingProgress(), lambda: False
            )
        )
    assert error.value.kind == ErrorKind.INVALID_INPUT


@pytest.mark.usefixtures("fake_mflux")
def test_missing_adapter_file_is_not_installed(tmp_path: Path) -> None:
    provider = KleinProvider(_settings(tmp_path))
    gone = LoraSpec(path=tmp_path / "gone.safetensors", scale=1.0)

    with pytest.raises(ProviderError) as error:
        run(provider.edit(_request(gone), RecordingProgress(), lambda: False))
    assert error.value.kind == ErrorKind.NOT_INSTALLED
    assert FakeFlux2KleinEdit.instances == []


def test_klein_base_installed_only_with_its_weights(tmp_path: Path) -> None:
    import app.services.inference.mflux_engine as engine_module

    monkey = pytest.MonkeyPatch()
    monkey.setattr(engine_module, "ml_available", lambda: True)
    try:
        settings = _settings(tmp_path)
        assert KleinBaseProvider(settings).is_installed is True
        empty = settings.model_copy(update={"training_base_model_dir": tmp_path / "nothing"})
        assert KleinBaseProvider(empty).is_installed is False
    finally:
        monkey.undo()
