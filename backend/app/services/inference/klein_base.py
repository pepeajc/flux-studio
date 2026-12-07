"""FLUX.2 Klein Base 4B provider — edits that apply a LoRA trained on that base (phase 6).

Plan §7 asks that an adapter is applied *only* to the model it was trained on (ADR 0011).
Edit adapters can only be trained on the non-distilled base, so this engine exists for them:
it never runs plain edits and Auto never picks it (registry.py).

Engine facts (mflux 0.24.0 `models/flux2/README.md` and `flux2_edit_generate.py`): the base
is not distilled, defaults to 50 steps and accepts guidance above 1.0. Measured on the M4 24 GB
(docs/research/benchmarks/2026-12-06-lora-train-fase-b.md): 512², 50 steps, with an adapter in
5 min 12 s, 11.35 GB footprint. Larger outputs are not measured, so the output is capped at
1 MP and the reference resized to it (reference tokens grow the time, as in flux3.py).

Text encoder: the FULL one. Unlike the distilled FAST engine, the base with mflux's small text
encoder ignores the reference and draws something unrelated (q4 and q8 alike); with the full
encoder q4 and q8 both keep the image (M4, 512², 20 steps, seed 42, no LoRA, 2026-12-07:
~130 s per edit including load).
"""

from pathlib import Path
from typing import Any, cast

from PIL import Image

from app.domain.jobs import ErrorKind, GenerationParameters
from app.services.inference.base import EditRequest, LoraSpec, ProviderError
from app.services.inference.mflux_engine import (
    MfluxEditProvider,
    MfluxModel,
    fit_output_size,
    lora_kwargs,
)

MAX_STEPS = 50
MIN_GUIDANCE = 1.0
MAX_GUIDANCE = 4.0
OUTPUT_MAX_PIXELS = 1024 * 1024

WEIGHTS_MARKER = "flux-2-klein-base-4b.safetensors"


def output_size(width: int, height: int) -> tuple[int, int]:
    return fit_output_size(width, height, OUTPUT_MAX_PIXELS)


class KleinBaseProvider(MfluxEditProvider):
    id = "flux2-klein-base-4b"
    name = "FLUX.2 Klein Base 4B"
    profile_label = "LoRA (Klein Base)"
    weights_marker = WEIGHTS_MARKER

    @property
    def enabled(self) -> bool:
        return self._settings.klein_base_provider_enabled

    @property
    def model_dir(self) -> Path:
        return self._settings.training_base_model_dir

    def _load_model(self, lora: LoraSpec | None) -> MfluxModel:
        from mflux.models.common.config import ModelConfig
        from mflux.models.flux2.variants import Flux2KleinEdit

        model = Flux2KleinEdit(
            quantize=self._settings.klein_base_quantize,
            model_path=str(self._settings.training_base_model_dir),
            model_config=ModelConfig.flux2_klein_base_4b(),
            small_text_encoder=self._settings.klein_base_small_text_encoder,
            **lora_kwargs(lora),
        )
        self._register_callbacks(model, self._settings.klein_base_mlx_cache_limit_gb)
        return cast(MfluxModel, model)

    def _output_size(self, width: int, height: int) -> tuple[int, int]:
        return output_size(width, height)

    def _prepare_reference(self, source: Image.Image, width: int, height: int) -> Image.Image:
        if source.size == (width, height):
            return source
        return source.convert("RGB").resize((width, height), Image.Resampling.LANCZOS)

    def _validate_parameters(self, parameters: GenerationParameters) -> None:
        if not 1 <= parameters.steps <= MAX_STEPS:
            raise ProviderError(
                ErrorKind.INVALID_INPUT, f"Klein Base edita con 1 a {MAX_STEPS} pasos."
            )
        if not MIN_GUIDANCE <= parameters.guidance <= MAX_GUIDANCE:
            raise ProviderError(
                ErrorKind.INVALID_INPUT,
                f"Klein Base acepta una fidelidad de {MIN_GUIDANCE:g} a {MAX_GUIDANCE:g}.",
            )

    def _generate(
        self, model: MfluxModel, request: EditRequest, reference: Path, width: int, height: int
    ) -> Any:
        return model.generate_image(
            seed=request.seed,
            prompt=request.prompt,
            num_inference_steps=request.parameters.steps,
            height=height,
            width=width,
            guidance=request.parameters.guidance,
            image_paths=[str(reference)],
        )
