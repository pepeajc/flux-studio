"""FLUX 3 Image Klein provider — the QUALITY engine (phase 5), mflux/MLX on Apple Silicon.

Runs the distilled checkpoint pre-quantized to 4 bits by the mflux community
(`mflux-community/flux-3-image-klein-mflux-q4`: text encoder, transformer and VAE already q4,
so no `quantize` at load). Lifecycle, progress, cancellation and error normalization live in
`mflux_engine.py`.

Cost control: mflux encodes a single reference at up to 4 MP regardless of the output size,
and time grows with the token count. The benchmark measured 1024² in and out (~35 s/step,
~9.5 min per edit, peak 5.7 GB MLX / 7.6 GB footprint), so the reference is resized to the
output size and the output is capped at that measured ~1 MP.

Engine facts: docs/research/flux3-klein.md and docs/research/benchmarks/2026-12-05-quality.md.
"""

from pathlib import Path
from typing import Any, cast

from PIL import Image

from app.domain.jobs import ErrorKind, GenerationParameters
from app.services.inference.base import EditRequest, LoraSpec, ProviderError
from app.services.inference.mflux_engine import MfluxEditProvider, MfluxModel, fit_output_size

DISTILLED_STEPS = 16
# 1024² is what the M4 benchmark measured; larger outputs are not verified on this machine.
OUTPUT_MAX_PIXELS = 1024 * 1024

WEIGHTS_MARKER = "transformer/0.safetensors"


def output_size(width: int, height: int) -> tuple[int, int]:
    """Follows the input aspect, snapped to multiples of 16 and capped at the measured 1 MP."""
    return fit_output_size(width, height, OUTPUT_MAX_PIXELS)


class Flux3KleinProvider(MfluxEditProvider):
    id = "flux3-image-klein"
    name = "FLUX 3 Image Klein"
    profile_label = "QUALITY"
    weights_marker = WEIGHTS_MARKER
    # No adapter can be trained for it locally (docs/research/lora-training.md §3).
    supports_lora = False

    @property
    def enabled(self) -> bool:
        return self._settings.flux3_provider_enabled

    @property
    def model_dir(self) -> Path:
        return self._settings.flux3_model_dir

    def _load_model(self, lora: LoraSpec | None) -> MfluxModel:
        del lora  # supports_lora = False: edit() refuses adapters before loading
        from mflux.models.common.config import ModelConfig
        from mflux.models.flux3.variants import Flux3KleinEdit

        model = Flux3KleinEdit(
            quantize=None,  # the weights are already 4-bit
            model_path=str(self._settings.flux3_model_dir),
            model_config=ModelConfig.flux3_image_klein(),
        )
        self._register_callbacks(model, self._settings.flux3_mlx_cache_limit_gb)
        return cast(MfluxModel, model)

    def _output_size(self, width: int, height: int) -> tuple[int, int]:
        return output_size(width, height)

    def _prepare_reference(self, source: Image.Image, width: int, height: int) -> Image.Image:
        """Same size as the output: keeps the reference tokens (and the time) as measured."""
        if source.size == (width, height):
            return source
        return source.convert("RGB").resize((width, height), Image.Resampling.LANCZOS)

    def _validate_parameters(self, parameters: GenerationParameters) -> None:
        """Only the distilled schedule (16 steps) was benchmarked; guidance does not apply."""
        if parameters.steps != DISTILLED_STEPS:
            raise ProviderError(
                ErrorKind.INVALID_INPUT,
                f"El motor QUALITY destilado edita con {DISTILLED_STEPS} pasos fijos.",
            )

    def _generate(
        self, model: MfluxModel, request: EditRequest, reference: Path, width: int, height: int
    ) -> Any:
        return model.generate_image(
            seed=request.seed,
            prompt=request.prompt,
            image_paths=[str(reference)],
            num_inference_steps=DISTILLED_STEPS,
            height=height,
            width=width,
        )

    def _after_generation(self, model: MfluxModel) -> None:
        """mflux caches every prompt's embeddings on the model; a resident model would grow."""
        cache = getattr(model, "prompt_cache", None)
        if isinstance(cache, dict):
            cache.clear()
