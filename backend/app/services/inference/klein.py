"""FLUX.2 Klein 4B provider — the FAST engine (phase 4), mflux/MLX on Apple Silicon.

Lifecycle, progress, cancellation and error normalization live in `mflux_engine.py`; this
module only knows how to load and call Klein with the benchmark-recommended setup (q4 + small
text encoder + MLX cache capped at 2 GB, the CLI's `--low-ram` behaviour).

Engine facts: docs/research/klein.md and docs/research/benchmarks/2026-12-04-klein4b.md.
"""

from pathlib import Path
from typing import Any, cast

from app.domain.jobs import ErrorKind, GenerationParameters
from app.services.inference.base import EditRequest, LoraSpec, ProviderError
from app.services.inference.mflux_engine import (
    MfluxEditProvider,
    MfluxModel,
    fit_output_size,
    lora_kwargs,
)

DISTILLED_STEPS = 4
GUIDANCE = 1.0
# Klein generates in multiples of 16 and up to 4 MP (help.bfl.ai; benchmark §Conclusión).
OUTPUT_MAX_PIXELS = 4_000_000

WEIGHTS_MARKER = "flux-2-klein-4b.safetensors"


def output_size(width: int, height: int) -> tuple[int, int]:
    """Follows the input aspect, snapped to multiples of 16 and capped at 4 MP."""
    return fit_output_size(width, height, OUTPUT_MAX_PIXELS)


class KleinProvider(MfluxEditProvider):
    id = "flux2-klein-4b"
    name = "FLUX.2 Klein 4B"
    profile_label = "FAST"
    weights_marker = WEIGHTS_MARKER

    @property
    def enabled(self) -> bool:
        return self._settings.klein_provider_enabled

    @property
    def model_dir(self) -> Path:
        return self._settings.klein_model_dir

    def _load_model(self, lora: LoraSpec | None) -> MfluxModel:
        from mflux.models.common.config import ModelConfig
        from mflux.models.flux2.variants import Flux2KleinEdit

        model = Flux2KleinEdit(
            quantize=self._settings.klein_quantize,
            model_path=str(self._settings.klein_model_dir),
            model_config=ModelConfig.flux2_klein_4b(),
            small_text_encoder=self._settings.klein_small_text_encoder,
            **lora_kwargs(lora),
        )
        self._register_callbacks(model, self._settings.klein_mlx_cache_limit_gb)
        return cast(MfluxModel, model)

    def _output_size(self, width: int, height: int) -> tuple[int, int]:
        return output_size(width, height)

    def _validate_parameters(self, parameters: GenerationParameters) -> None:
        """The distilled engine runs 4 fixed steps; anything else would quietly produce garbage."""
        if parameters.steps != DISTILLED_STEPS:
            raise ProviderError(
                ErrorKind.INVALID_INPUT,
                f"El motor FAST destilado edita con {DISTILLED_STEPS} pasos fijos.",
            )

    def _generate(
        self, model: MfluxModel, request: EditRequest, reference: Path, width: int, height: int
    ) -> Any:
        return model.generate_image(
            seed=request.seed,
            prompt=request.prompt,
            num_inference_steps=DISTILLED_STEPS,
            height=height,
            width=width,
            guidance=GUIDANCE,
            image_paths=[str(reference)],
        )
