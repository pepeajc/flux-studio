"""Camera-angle engine: Qwen-Image-Edit-2511 + the fal Multiple-Angles LoRA (B-23, ADR 0013).

The same play seen from another camera, keeping players and poses. Measured on the M4 24 GB
(docs/research/benchmarks/2026-12-08-b23-angulos-luz.md, annex 1): 6 of 8 edits moved the camera
and kept the play, with a 29.6 GB MLX peak (heavy swap). A 1024x576 edit takes ~8.5 min with the
load included since the unused negative prediction is skipped (B-42; 13 min before).
FAST/QUALITY and an own LoRA on Klein Base did not (0 of 32; 1 of 2).

The recipe is the measured one and is not adjustable:

- q4, mflux `--low-ram` (transformer and text encoder freed after the image), MLX cache 2 GB.
- Lightning 8-step LoRA at 1.0 (guidance 1.0) + the angle LoRA at 0.9 (fal card), both baked
  into the weights at load time.
- The angle IS the prompt: `<sks> [azimuth] [elevation] [distance]`, the format the LoRA was
  trained on. The user's instruction is not sent (it is not part of the measured recipe).
- Low RAM frees the weights after each image, so the model is loaded for every edit and
  released afterwards; it never stays resident.

mflux predicts a second (negative) noise in every step even with guidance 1.0, where it cancels
out: `skip_unused_negative_noise` avoids computing it.

Two mflux 0.24 gaps, both needed for the camera to move (docs/development.md):

- Key prefix: the fal file uses the diffusers PEFT prefix `transformer.`; mflux only maps
  `diffusion_model.`. The configured LoRA file is the renamed copy (`mflux-keys.safetensors`).
- Modulation linears (`img_mod.1`, `txt_mod.1`) are missing from mflux's Qwen LoRA mapping, so
  240 of the LoRA's 1680 keys were dropped: `patch_modulation_mapping` adds them.
"""

import logging
from pathlib import Path
from typing import Any, cast

from PIL import Image

from app.domain.jobs import ErrorKind, GenerationParameters
from app.services.inference.base import (
    CancelCheck,
    EditRequest,
    EditResult,
    LoraSpec,
    ProgressReporter,
    ProviderError,
)
from app.services.inference.mflux_engine import MfluxEditProvider, MfluxModel, fit_output_size

logger = logging.getLogger(__name__)

# Trained poses of the LoRA (azimuth every 45°, elevation -30/0/30/60°). Angles in between do not
# work, and `right45` + `elevated` is left out: the defender hid the player with the ball
# (B-23 report, annex 4).
ANGLES: dict[str, str] = {
    "left45": "<sks> front-left quarter view eye-level shot medium shot",
    "right45": "<sks> front-right quarter view eye-level shot medium shot",
    "low30": "<sks> front view low-angle shot medium shot",
    "high30": "<sks> front view elevated shot medium shot",
    "high60": "<sks> front view high-angle shot medium shot",
    "left45low30": "<sks> front-left quarter view low-angle shot medium shot",
    "right45low30": "<sks> front-right quarter view low-angle shot medium shot",
    "left45high30": "<sks> front-left quarter view elevated shot medium shot",
}

STEPS = 8  # Lightning 8-step
GUIDANCE = 1.0  # Lightning is distilled for CFG 1.0
LIGHTNING_SCALE = 1.0
OUTPUT_MAX_PIXELS = 1024 * 1024
# Peak MLX memory of one edit on the M4 24 GB (annex 1 of the B-23 report).
MEASURED_PEAK_BYTES = 29_600_000_000

WEIGHTS_MARKER = "model_index.json"

_PATCH_FLAG = "_flux_studio_modulation_patch"
_GUIDANCE_PATCH_FLAG = "_flux_studio_guidance_patch"


def output_size(width: int, height: int) -> tuple[int, int]:
    return fit_output_size(width, height, OUTPUT_MAX_PIXELS)


def patch_modulation_mapping() -> None:
    """Adds the adaLN modulation linears to mflux's Qwen LoRA mapping (idempotent).

    In diffusers they are `img_mod.1`/`txt_mod.1`; mflux names them `img_mod_linear`/
    `txt_mod_linear`. Without them the angle LoRA loads with 240 unmatched keys and the camera
    does not move (M4, 2026-12-09).
    """
    from mflux.models.common.lora.mapping.lora_mapping import LoRATarget
    from mflux.models.qwen.weights.qwen_lora_mapping import QwenLoRAMapping

    if getattr(QwenLoRAMapping, _PATCH_FLAG, False):
        return
    original = QwenLoRAMapping.get_mapping

    def get_mapping() -> list[Any]:
        targets = list(original())
        for stream in ("img", "txt"):
            prefix = f"diffusion_model.transformer_blocks.{{block}}.{stream}_mod.1"
            targets.append(
                LoRATarget(
                    model_path=f"transformer_blocks.{{block}}.{stream}_mod_linear",
                    possible_up_patterns=[f"{prefix}.lora_B.weight"],
                    possible_down_patterns=[f"{prefix}.lora_A.weight"],
                    possible_alpha_patterns=[],
                )
            )
        return targets

    QwenLoRAMapping.get_mapping = staticmethod(get_mapping)
    setattr(QwenLoRAMapping, _PATCH_FLAG, True)


def skip_unused_negative_noise() -> None:
    """With guidance 1.0, uses the positive noise as is (idempotent).

    mflux computes `neg + guidance * (pos - neg)`, rescaled to the norm of `pos`: with guidance
    1.0 that is `pos`. MLX is lazy, so a negative prediction nobody reads is never evaluated and
    each step runs the transformer once instead of twice. M4, 2026-12-23: 507 s instead of 778 s
    for the same edit, mean pixel difference 0.4/255 (B-23 report, annex 4).
    """
    from mflux.models.qwen.variants.txt2img.qwen_image import QwenImage

    if getattr(QwenImage, _GUIDANCE_PATCH_FLAG, False):
        return
    original = QwenImage.compute_guided_noise

    def compute_guided_noise(noise: Any, noise_negative: Any, guidance: float) -> Any:
        if guidance == 1.0:
            return noise
        return original(noise, noise_negative, guidance)

    QwenImage.compute_guided_noise = staticmethod(compute_guided_noise)
    setattr(QwenImage, _GUIDANCE_PATCH_FLAG, True)


class QwenAnglesProvider(MfluxEditProvider):
    id = "qwen-image-edit-2511-angles"
    name = "Qwen-Image-Edit-2511 (ángulos)"
    profile_label = "de ángulos"
    weights_marker = WEIGHTS_MARKER
    # Its two LoRAs are part of the engine; user adapters are not applied here (ADR 0011).
    supports_lora = False

    @property
    def enabled(self) -> bool:
        return self._settings.qwen_angles_provider_enabled

    @property
    def model_dir(self) -> Path:
        return self._settings.qwen_angles_model_dir

    @property
    def is_installed(self) -> bool:
        """Weights plus both LoRA files: without either the angle recipe cannot run."""
        return (
            super().is_installed
            and self._settings.qwen_angles_lightning_path.is_file()
            and self._settings.qwen_angles_lora_path.is_file()
        )

    async def edit(
        self, request: EditRequest, progress: ProgressReporter, is_cancelled: CancelCheck
    ) -> EditResult:
        if request.angle not in ANGLES:
            raise ProviderError(
                ErrorKind.INVALID_INPUT,
                f"El motor {self.profile_label} necesita un ángulo: {', '.join(ANGLES)}.",
            )
        logger.info(
            "%s: one edit needs ~%.1f GB of MLX memory (measured peak); expect swap on 24 GB",
            self.name,
            MEASURED_PEAK_BYTES / 10**9,
        )
        try:
            return await super().edit(request, progress, is_cancelled)
        finally:
            # Low RAM freed the weights during the run: the model cannot serve another edit.
            await self.release()

    def _load_model(self, lora: LoraSpec | None) -> MfluxModel:
        del lora  # never set: supports_lora is False
        from mflux.models.common.config import ModelConfig
        from mflux.models.qwen.variants.edit.qwen_image_edit import QwenImageEdit

        patch_modulation_mapping()
        skip_unused_negative_noise()
        settings = self._settings
        model = QwenImageEdit(
            model_config=ModelConfig.qwen_image_edit_2511(),
            quantize=settings.qwen_angles_quantize,
            model_path=str(settings.qwen_angles_model_dir),
            lora_paths=[
                str(settings.qwen_angles_lightning_path),
                str(settings.qwen_angles_lora_path),
            ],
            lora_scales=[LIGHTNING_SCALE, settings.qwen_angles_lora_scale],
        )
        self._register_callbacks(model, settings.qwen_angles_mlx_cache_limit_gb, keep_weights=False)
        return cast(MfluxModel, model)

    def _output_size(self, width: int, height: int) -> tuple[int, int]:
        return output_size(width, height)

    def _prepare_reference(self, source: Image.Image, width: int, height: int) -> Image.Image:
        if source.size == (width, height):
            return source
        return source.convert("RGB").resize((width, height), Image.Resampling.LANCZOS)

    def _validate_parameters(self, parameters: GenerationParameters) -> None:
        if parameters.steps != STEPS:
            raise ProviderError(
                ErrorKind.INVALID_INPUT, f"El motor {self.profile_label} usa {STEPS} pasos fijos."
            )
        if parameters.guidance != GUIDANCE:
            raise ProviderError(
                ErrorKind.INVALID_INPUT,
                f"El motor {self.profile_label} usa una fidelidad fija de {GUIDANCE:g}.",
            )

    def _generate(
        self, model: MfluxModel, request: EditRequest, reference: Path, width: int, height: int
    ) -> Any:
        assert request.angle is not None  # checked in edit()
        return model.generate_image(
            seed=request.seed,
            prompt=ANGLES[request.angle],
            image_paths=[str(reference)],
            num_inference_steps=STEPS,
            height=height,
            width=width,
            guidance=GUIDANCE,
            scheduler="linear",
            negative_prompt="",
        )
