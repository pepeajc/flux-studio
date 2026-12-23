"""Camera-angle engine (Qwen-Image-Edit-2511 + angle LoRA, ADR 0013) with a fake mflux.

The real recipe was validated on the M4 (B-23 report, annex 1); these tests pin that the provider
sends exactly that recipe and manages the low-RAM lifecycle (load per edit, release after).
"""

import io
import sys
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from app.core.errors import AppError
from app.domain.jobs import ErrorKind, GenerationParameters
from app.services.inference.base import EditRequest, LoraSpec, ProviderError
from app.services.inference.qwen_angles import (
    ANGLES,
    QwenAnglesProvider,
    output_size,
    patch_modulation_mapping,
    skip_unused_negative_noise,
)
from app.services.inference.registry import ProviderRegistry
from tests.conftest import make_settings
from tests.fake_mflux import (
    FakeMemorySaver,
    FakeQwenImageEdit,
    RecordingProgress,
    install_fake_mflux,
    run,
)
from tests.images import image_bytes


def _install_weights(tmp_path: Path) -> dict[str, Any]:
    weights = tmp_path / "qwen"
    weights.mkdir(parents=True, exist_ok=True)
    (weights / "model_index.json").write_text("{}")
    lightning = tmp_path / "lightning.safetensors"
    lightning.write_bytes(b"fake")
    angle_lora = tmp_path / "mflux-keys.safetensors"
    angle_lora.write_bytes(b"fake")
    return {
        "qwen_angles_provider_enabled": True,
        "qwen_angles_model_dir": weights,
        "qwen_angles_lightning_path": lightning,
        "qwen_angles_lora_path": angle_lora,
    }


def _provider(tmp_path: Path, **overrides: Any) -> QwenAnglesProvider:
    values = {**_install_weights(tmp_path), **overrides}
    return QwenAnglesProvider(make_settings(tmp_path / "storage", **values))


def _request(
    angle: str | None = "left45", steps: int = 8, guidance: float = 1.0, **extra: Any
) -> EditRequest:
    return EditRequest(
        image=image_bytes(size=(320, 180)),
        prompt="misma jugada desde otra cámara",
        parameters=GenerationParameters(seed=None, steps=steps, guidance=guidance),
        seed=42,
        angle=angle,
        **extra,
    )


def test_edit_runs_the_measured_recipe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install_fake_mflux(monkeypatch)
    provider = _provider(tmp_path)
    progress = RecordingProgress()

    result = run(provider.edit(_request("low30"), progress, lambda: False))

    model = FakeQwenImageEdit.instances[0]
    settings = provider._settings
    assert model.model_config == "qwen-image-edit-2511-config"
    assert model.quantize == 4
    assert model.lora_paths == [
        str(settings.qwen_angles_lightning_path),
        str(settings.qwen_angles_lora_path),
    ]
    assert model.lora_scales == [1.0, 0.9]
    call = model.last_call
    # The angle is the prompt, in the LoRA's trained format; the user's text is not sent.
    assert call["prompt"] == ANGLES["low30"] == "<sks> front view low-angle shot medium shot"
    assert (call["steps"], call["guidance"]) == (8, 1.0)
    assert (call["scheduler"], call["negative_prompt"]) == ("linear", "")
    assert (call["width"], call["height"]) == (320, 176)  # multiples of 16
    # Low RAM: mflux frees the transformer and the text encoder after the image.
    saver = FakeMemorySaver.instances[0]
    assert (saver.keep_transformer, saver.keep_text_encoder) == (False, False)
    assert progress.steps[-1] == (8, 8) and len(progress.steps) == 8
    assert Image.open(io.BytesIO(result.image_png)).size == (320, 176)


def test_model_is_loaded_per_edit_and_released_after(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Low RAM leaves no usable model behind, so it must not stay resident."""
    install_fake_mflux(monkeypatch)
    provider = _provider(tmp_path)

    run(provider.edit(_request("left45"), RecordingProgress(), lambda: False))
    assert not provider.is_loaded
    run(provider.edit(_request("right45"), RecordingProgress(), lambda: False))

    assert len(FakeQwenImageEdit.instances) == 2
    assert not provider.is_loaded


def test_model_is_released_when_the_edit_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_fake_mflux(monkeypatch)
    FakeQwenImageEdit.fail_with = RuntimeError("boom")
    provider = _provider(tmp_path)

    with pytest.raises(ProviderError) as error:
        run(provider.edit(_request(), RecordingProgress(), lambda: False))

    assert error.value.kind == ErrorKind.INFERENCE
    assert not provider.is_loaded


@pytest.mark.parametrize("angle", [None, "left30", ""])
def test_an_unknown_angle_is_refused_before_loading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, angle: str | None
) -> None:
    install_fake_mflux(monkeypatch)
    provider = _provider(tmp_path)

    with pytest.raises(ProviderError) as error:
        run(provider.edit(_request(angle), RecordingProgress(), lambda: False))

    assert error.value.kind == ErrorKind.INVALID_INPUT
    assert FakeQwenImageEdit.instances == []


@pytest.mark.parametrize(("steps", "guidance"), [(4, 1.0), (8, 3.5)])
def test_parameters_outside_the_recipe_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, steps: int, guidance: float
) -> None:
    install_fake_mflux(monkeypatch)
    provider = _provider(tmp_path)

    with pytest.raises(ProviderError) as error:
        run(
            provider.edit(
                _request(steps=steps, guidance=guidance), RecordingProgress(), lambda: False
            )
        )

    assert error.value.kind == ErrorKind.INVALID_INPUT
    assert FakeQwenImageEdit.instances == []


def test_user_adapters_are_not_applied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install_fake_mflux(monkeypatch)
    provider = _provider(tmp_path)
    adapter = tmp_path / "adapter.safetensors"
    adapter.write_bytes(b"fake")

    with pytest.raises(ProviderError) as error:
        run(
            provider.edit(
                _request(lora=LoraSpec(path=adapter, scale=1.0)), RecordingProgress(), lambda: False
            )
        )

    assert error.value.kind == ErrorKind.INVALID_INPUT


@pytest.mark.parametrize("missing", ["qwen_angles_lightning_path", "qwen_angles_lora_path"])
def test_it_is_not_installed_without_either_lora(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    install_fake_mflux(monkeypatch)
    provider = _provider(tmp_path, **{missing: tmp_path / "missing.safetensors"})

    assert not provider.is_installed
    with pytest.raises(ProviderError) as error:
        run(provider.edit(_request(), RecordingProgress(), lambda: False))
    assert error.value.kind == ErrorKind.NOT_INSTALLED


def test_patch_adds_the_modulation_linears_once(monkeypatch: pytest.MonkeyPatch) -> None:
    install_fake_mflux(monkeypatch)
    mapping = sys.modules["mflux.models.qwen.weights.qwen_lora_mapping"].QwenLoRAMapping

    patch_modulation_mapping()
    patch_modulation_mapping()

    paths = [target.model_path for target in mapping.get_mapping()]
    assert paths == [
        "transformer_blocks.{block}.attn.to_q",
        "transformer_blocks.{block}.img_mod_linear",
        "transformer_blocks.{block}.txt_mod_linear",
    ]
    img = mapping.get_mapping()[1]
    assert img.possible_up_patterns == [
        "diffusion_model.transformer_blocks.{block}.img_mod.1.lora_B.weight"
    ]
    assert img.possible_down_patterns == [
        "diffusion_model.transformer_blocks.{block}.img_mod.1.lora_A.weight"
    ]


class _Unread:
    """A lazy prediction: using it in any arithmetic fails the test."""

    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"the negative noise was read ({name})")


def test_negative_noise_is_not_read_with_the_recipe_guidance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_fake_mflux(monkeypatch)
    qwen_image = sys.modules["mflux.models.qwen.variants.txt2img.qwen_image"].QwenImage

    skip_unused_negative_noise()
    skip_unused_negative_noise()

    assert qwen_image.compute_guided_noise(3.0, _Unread(), 1.0) == 3.0
    assert qwen_image.compute_guided_noise(3.0, 1.0, 0.5) == 2.0  # other guidance: untouched


def test_loading_the_engine_skips_the_negative_noise(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_fake_mflux(monkeypatch)

    run(_provider(tmp_path).edit(_request(), RecordingProgress(), lambda: False))

    qwen_image = sys.modules["mflux.models.qwen.variants.txt2img.qwen_image"].QwenImage
    assert qwen_image.compute_guided_noise(3.0, _Unread(), 1.0) == 3.0


def test_output_size_is_capped_at_one_megapixel() -> None:
    assert output_size(1024, 576) == (1024, 576)  # the measured size
    big = output_size(4000, 2250)
    assert big[0] * big[1] <= 1024 * 1024
    assert big[0] % 16 == 0 and big[1] % 16 == 0


def test_registry_resolves_angles_only_when_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_fake_mflux(monkeypatch)
    installed = ProviderRegistry(
        make_settings(tmp_path / "a", enable_mock_provider=False, **_install_weights(tmp_path))
    )
    assert installed.resolve_angles() is installed.qwen_angles
    assert installed.qwen_angles.id in installed.installed_model_ids
    # Auto never picks it: with no other engine installed, Auto has nothing to run.
    with pytest.raises(AppError):
        installed.resolve("auto")

    development = ProviderRegistry(make_settings(tmp_path / "b"))
    assert development.resolve_angles() is development.mock

    with pytest.raises(AppError) as error:
        ProviderRegistry(make_settings(tmp_path / "c", enable_mock_provider=False)).resolve_angles()
    assert error.value.status_code == 409
