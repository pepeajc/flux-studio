"""Static model catalog.

Entries are the candidates from docs/FLUX_STUDIO_PLAN.md §2. Facts stay `None` and UNVERIFIED
until checked in docs/research/. No TRAINING model is registered until one is chosen in phase 6.

Engine facts for klein come from docs/research/klein.md and the M4 24 GB benchmark of
2026-12-04: distilled 4B (Apache 2.0), 4 fixed steps, guidance 1.0, max 256 prompt tokens with
the small text encoder, up to 4 MP in multiples of 16, peak memory ~9-10.3 GB measured.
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

MODEL_DEFINITIONS: tuple[ModelDefinition, ...] = (
    ModelDefinition(
        id="flux1-kontext-dev",
        name="FLUX.1 Kontext [dev]",
        family="flux1",
        profile=ModelProfile.QUALITY,
        variant="dev",
        source=None,
        license=None,
        estimated_memory_bytes=None,
        target_capabilities=(Capability.IMAGE_EDIT,),
        verification=Verification.UNVERIFIED,
        notes=(
            "Candidato para QUALITY. Acceso a los pesos, licencia y viabilidad en Apple Silicon "
            "pendientes de verificar (Fase 5)."
        ),
        engine_spec=None,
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
)


def list_model_definitions() -> tuple[ModelDefinition, ...]:
    return MODEL_DEFINITIONS


def get_model_runtime(
    model_id: str, installed_model_ids: frozenset[str] = frozenset()
) -> ModelRuntime:
    if model_id in installed_model_ids:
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
    return ModelRuntime(
        model_id=model_id,
        status=RuntimeStatus.NOT_INSTALLED,
        detail="Todavía no hay un motor implementado para este modelo.",
    )
