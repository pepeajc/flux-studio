"""Static model catalog.

Entries are the candidates from docs/FLUX_STUDIO_PLAN.md §2. Facts stay `None` and UNVERIFIED
until checked in docs/research/. The TRAINING profile is FLUX.2 Klein Base 4B (phase 6): it is
the base edit LoRAs are trained on and the only engine that applies them (ADR 0011).

Engine facts for klein come from docs/research/klein.md and the M4 24 GB benchmark of
2026-12-04: distilled 4B (Apache 2.0), 4 fixed steps, guidance 1.0, max 256 prompt tokens with
the small text encoder, up to 4 MP in multiples of 16, peak memory ~9-10.3 GB measured.

Engine facts for FLUX 3 Image Klein come from docs/research/flux3-klein.md and the M4 24 GB
benchmark of 2026-12-05 (QUALITY; Kontext [dev] was measured and discarded there).
"""

from app.domain.models import (
    Capability,
    EngineSpec,
    ModelDefinition,
    ModelProfile,
    ModelRuntime,
    ParameterSpec,
    RuntimeStatus,
    Verification,
)

KLEIN_ENGINE_SPEC = EngineSpec(
    max_prompt_tokens=256,
    max_megapixels=4.0,
    dimension_multiple=16,
    parameters=(
        # Distilled: 4 fixed steps and guidance 1.0 (no negative prompt). Not adjustable.
        ParameterSpec(key="steps", min=4, max=4, default=4, step=1, adjustable=False),
        ParameterSpec(key="guidance", min=1.0, max=1.0, default=1.0, step=1.0, adjustable=False),
    ),
)

CLOUDFLARE_KLEIN_ENGINE_SPEC = EngineSpec(
    # Cloudflare does not publish a prompt-token cap; the editor still limits the instruction.
    max_prompt_tokens=None,
    # 1920x1920 is the host's output limit (changelog 2026-01-15).
    max_megapixels=(1920 * 1920) / 1_000_000,
    dimension_multiple=16,
    parameters=(
        # Same distilled checkpoint as FAST: 4 fixed steps at guidance 1.0.
        ParameterSpec(key="steps", min=4, max=4, default=4, step=1, adjustable=False),
        ParameterSpec(key="guidance", min=1.0, max=1.0, default=1.0, step=1.0, adjustable=False),
    ),
)

FLUX3_ENGINE_SPEC = EngineSpec(
    # mflux encodes up to 4096 tokens (no official limit published).
    max_prompt_tokens=4096,
    # Output capped at the 1024² measured on the M4 (services/inference/flux3.py).
    max_megapixels=1.05,
    dimension_multiple=16,
    parameters=(
        # Distilled: 16 fixed steps; guidance does not exist for this checkpoint.
        ParameterSpec(key="steps", min=16, max=16, default=16, step=1, adjustable=False),
    ),
)

KLEIN_BASE_ENGINE_SPEC = EngineSpec(
    max_prompt_tokens=512,  # full text encoder: mflux max_sequence_length for the base
    # Output capped at 1 MP (services/inference/klein_base.py); only 512² is measured.
    max_megapixels=1.05,
    dimension_multiple=16,
    parameters=(
        # Non-distilled: mflux defaults to 50 steps and accepts guidance above 1.0 (mflux 0.24.0
        # models/flux2/README.md). The M4 measured 50 steps at guidance 1.0.
        ParameterSpec(key="steps", min=1, max=50, default=50, step=1, adjustable=True),
        ParameterSpec(key="guidance", min=1.0, max=4.0, default=1.0, step=0.5, adjustable=True),
    ),
)

QWEN_ANGLES_ENGINE_SPEC = EngineSpec(
    # The angle IS the prompt (a fixed `<sks> …` phrase per angle); the user's text is not sent.
    max_prompt_tokens=None,
    # Output capped at 1 MP (services/inference/qwen_angles.py); 1024x576 is the measured size.
    max_megapixels=1.05,
    dimension_multiple=16,
    parameters=(
        # Lightning 8-step at guidance 1.0: the measured recipe (B-23), not adjustable.
        ParameterSpec(key="steps", min=8, max=8, default=8, step=1, adjustable=False),
        ParameterSpec(key="guidance", min=1.0, max=1.0, default=1.0, step=1.0, adjustable=False),
    ),
)

MODEL_DEFINITIONS: tuple[ModelDefinition, ...] = (
    ModelDefinition(
        id="flux3-image-klein",
        name="FLUX 3 Image Klein",
        family="flux3",
        profile=ModelProfile.QUALITY,
        variant="destilado (16 pasos), MLX q4",
        source="mflux-community/flux-3-image-klein-mflux-q4 (Hugging Face)",
        license="FLUX Kommunity License v1.0",
        # Peak process footprint measured on the M4 24 GB benchmark (512² run): 7.83 GB.
        estimated_memory_bytes=7_830_000_000,
        target_capabilities=(Capability.IMAGE_EDIT,),
        verification=Verification.VERIFIED,
        notes=(
            "Motor QUALITY (mflux/MLX). Salida hasta ~1 MP (la medida en el equipo). Benchmark "
            "del M4 24 GB: pico 5,7 GB MLX y ~9,5 min por edición a 1024² "
            "(docs/research/benchmarks/2026-12-05-quality.md). Prefiere instrucciones que "
            "describan la escena completa."
        ),
        engine_spec=FLUX3_ENGINE_SPEC,
    ),
    ModelDefinition(
        id="flux2-klein-4b",
        name="FLUX.2 Klein 4B",
        family="flux2",
        profile=ModelProfile.FAST,
        variant="destilado (4 pasos, guidance 1.0)",
        source="black-forest-labs/FLUX.2-klein-4B (Hugging Face)",
        license="Apache-2.0",
        # Peak measured on the M4 24 GB benchmark, config E (two-image process): 10.33 GB.
        estimated_memory_bytes=10_330_000_000,
        target_capabilities=(Capability.IMAGE_EDIT,),
        verification=Verification.VERIFIED,
        notes=(
            "Motor FAST (mflux/MLX). Edición con 1–4 imágenes de referencia; sin prompt "
            "upsampling. Benchmark del M4 24 GB: pico 9–10,3 GB a 1024², ~46 s T2I, ~2 min "
            "edición (docs/research/benchmarks/2026-12-04-klein4b.md)."
        ),
        engine_spec=KLEIN_ENGINE_SPEC,
    ),
    ModelDefinition(
        id="flux2-klein-4b-cloudflare",
        name="FLUX.2 Klein 4B (nube)",
        family="flux2",
        profile=ModelProfile.FAST,
        variant="destilado (4 pasos, guidance 1.0) · Cloudflare Workers AI",
        source="@cf/black-forest-labs/flux-2-klein-4b (Cloudflare Workers AI)",
        license="BFL Terms of Service",
        # It runs on Cloudflare, not in this machine's memory.
        estimated_memory_bytes=None,
        target_capabilities=(Capability.IMAGE_EDIT,),
        verification=Verification.VERIFIED,
        notes=(
            "Mismo modelo que FAST, ejecutado en Cloudflare Workers AI; solo se elige a mano "
            "(`cloud`), nunca Auto. Referencias de menos de 512 px (el provider reduce la copia "
            "de trabajo) y salida de 256 a 1920 px con 4 pasos fijos. Cuota gratuita de 10.000 "
            "neuronas/día; las imágenes salen del equipo (Cloudflare declara zero data retention). "
            "No admite LoRA ni el motor de ángulos. Requiere FLUX_STUDIO_CLOUDFLARE_* "
            "(docs/development.md). Verificado con una llamada real el 2026-12-12."
        ),
        engine_spec=CLOUDFLARE_KLEIN_ENGINE_SPEC,
        cloud=True,
    ),
    ModelDefinition(
        id="flux2-klein-base-4b",
        name="FLUX.2 Klein Base 4B",
        family="flux2",
        profile=ModelProfile.TRAINING,
        variant="base sin destilar (hasta 50 pasos), MLX q4, text encoder completo",
        source="black-forest-labs/FLUX.2-klein-base-4B (Hugging Face, revisión a3b4f48)",
        license="Apache-2.0",
        # Peak footprint of the base + adapter edit measured on the M4 24 GB (512², 50 steps).
        estimated_memory_bytes=11_350_000_000,
        target_capabilities=(Capability.IMAGE_EDIT, Capability.LORA_TRAINING),
        verification=Verification.VERIFIED,
        notes=(
            "Base de entrenamiento de los LoRA de edición. En el editor solo se usa para aplicar "
            "un adaptador entrenado sobre él; Auto nunca lo elige. Benchmark del M4 24 GB: "
            "edición 512² × 50 pasos con adaptador en ~5 min "
            "(docs/research/benchmarks/2026-12-06-lora-train-fase-b.md)."
        ),
        engine_spec=KLEIN_BASE_ENGINE_SPEC,
    ),
    ModelDefinition(
        id="qwen-image-edit-2511-angles",
        name="Qwen-Image-Edit-2511 · ángulos",
        family="qwen-image",
        profile=ModelProfile.ANGLES,
        variant="q4 + Lightning 8 pasos + LoRA de ángulos (fal) a 0,9, low RAM",
        source=(
            "Qwen/Qwen-Image-Edit-2511 @ 6f3ccc0, lightx2v/Qwen-Image-Edit-2511-Lightning @ "
            "107d238, fal/Qwen-Image-Edit-2511-Multiple-Angles-LoRA @ e306622 (Hugging Face)"
        ),
        # The three model cards declare Apache-2.0 (checked in the downloaded READMEs).
        license="Apache-2.0",
        # Peak MLX memory of one 1024x576 edit on the M4 24 GB (above the RAM: heavy swap).
        estimated_memory_bytes=29_600_000_000,
        target_capabilities=(Capability.IMAGE_EDIT,),
        verification=Verification.VERIFIED,
        notes=(
            "Cambia el ángulo de cámara conservando la escena (8 ángulos predefinidos). Solo se "
            "elige a mano; Auto nunca lo usa. M4 24 GB: ~8,5 min por edición de 1024×576 "
            "con la carga incluida (más con fotos mayores o el equipo ocupado), pico de "
            "29,6 GB con swap; 6 de 8 ediciones correctas "
            "(docs/research/benchmarks/2026-12-08-b23-angulos-luz.md)."
        ),
        engine_spec=QWEN_ANGLES_ENGINE_SPEC,
    ),
)


def list_model_definitions() -> tuple[ModelDefinition, ...]:
    return MODEL_DEFINITIONS


def get_model_definition(model_id: str) -> ModelDefinition | None:
    return next((m for m in MODEL_DEFINITIONS if m.id == model_id), None)


def get_model_runtime(
    model_id: str, installed_model_ids: frozenset[str] = frozenset()
) -> ModelRuntime:
    if model_id in installed_model_ids:
        if model_id == "flux2-klein-4b-cloudflare":
            return ModelRuntime(
                model_id=model_id,
                status=RuntimeStatus.AVAILABLE,
                detail="Configurado; la edición se ejecuta en Cloudflare Workers AI.",
            )
        return ModelRuntime(
            model_id=model_id,
            status=RuntimeStatus.AVAILABLE,
            detail="Motor instalado; se carga al lanzar una edición.",
        )
    if model_id == "flux2-klein-4b":
        return ModelRuntime(
            model_id=model_id,
            status=RuntimeStatus.NOT_INSTALLED,
            detail=(
                "Instala el grupo de dependencias `ml` del backend y los pesos en "
                "models/FLUX.2-klein-4B (ver docs/development.md)."
            ),
        )
    if model_id == "flux2-klein-base-4b":
        return ModelRuntime(
            model_id=model_id,
            status=RuntimeStatus.NOT_INSTALLED,
            detail=(
                "Instala el grupo de dependencias `ml` del backend y los pesos en "
                "models/FLUX.2-klein-base-4B (ver docs/development.md)."
            ),
        )
    if model_id == "qwen-image-edit-2511-angles":
        return ModelRuntime(
            model_id=model_id,
            status=RuntimeStatus.NOT_INSTALLED,
            detail=(
                "Instala el grupo de dependencias `ml` del backend, los pesos en "
                "models/Qwen-Image-Edit-2511 y sus dos LoRA (ver docs/development.md)."
            ),
        )
    if model_id == "flux3-image-klein":
        return ModelRuntime(
            model_id=model_id,
            status=RuntimeStatus.NOT_INSTALLED,
            detail=(
                "Instala el grupo de dependencias `ml` del backend y los pesos en "
                "models/flux-3-image-klein-mflux-q4 (ver docs/development.md)."
            ),
        )
    if model_id == "flux2-klein-4b-cloudflare":
        return ModelRuntime(
            model_id=model_id,
            status=RuntimeStatus.NOT_INSTALLED,
            detail=(
                "Configura la cuenta y el token de Cloudflare "
                "(FLUX_STUDIO_CLOUDFLARE_ACCOUNT_ID / ..._API_TOKEN, o CLOUDFLARE_* en "
                "local.env; ver docs/development.md)."
            ),
        )
    return ModelRuntime(
        model_id=model_id,
        status=RuntimeStatus.NOT_INSTALLED,
        detail="Todavía no hay un motor implementado para este modelo.",
    )
