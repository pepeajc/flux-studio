"""Static model catalog.

Entries are the candidates from docs/FLUX_STUDIO_PLAN.md §2. Their facts stay `None` and
`UNVERIFIED` until checked in docs/research/ (phases 4 and 5). No TRAINING model is registered
until one is chosen in phase 6.
"""

from app.domain.models import (
    Capability,
    ModelDefinition,
    ModelProfile,
    ModelRuntime,
    RuntimeStatus,
    Verification,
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
    ),
    ModelDefinition(
        id="flux2-klein-4b",
        name="FLUX.2 Klein 4B",
        family="flux2",
        profile=ModelProfile.FAST,
        variant=None,
        source=None,
        license=None,
        estimated_memory_bytes=None,
        target_capabilities=(Capability.IMAGE_EDIT,),
        verification=Verification.UNVERIFIED,
        notes=(
            "Candidato para FAST. Variante exacta, capacidades de edición, licencia y requisitos "
            "pendientes de verificar (Fase 4)."
        ),
    ),
)


def list_model_definitions() -> tuple[ModelDefinition, ...]:
    return MODEL_DEFINITIONS


def get_model_runtime(model_id: str) -> ModelRuntime:
    # No providers exist yet (phases 4-5), so nothing can be installed or loaded.
    return ModelRuntime(
        model_id=model_id,
        status=RuntimeStatus.NOT_INSTALLED,
        detail="Todavía no hay un motor implementado para este modelo.",
    )
