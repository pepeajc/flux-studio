from pydantic import BaseModel, Field

from app.domain.models import (
    Capability,
    ModelDefinition,
    ModelProfile,
    ModelRuntime,
    RuntimeStatus,
    Verification,
)


class ModelRuntimeInfo(BaseModel):
    """Mirror of `ModelRuntimeInfo` in `frontend/src/types/api.ts`."""

    status: RuntimeStatus
    detail: str | None


class ModelInfo(BaseModel):
    """Mirror of `ModelInfo` in `frontend/src/types/api.ts`.

    `null` means unknown/unverified, never "none".
    """

    id: str
    name: str
    family: str
    profile: ModelProfile
    variant: str | None
    source: str | None
    license: str | None
    estimated_memory_bytes: int | None
    target_capabilities: list[Capability] = Field(
        description="What the product intends to use the model for; confirmed only if verified."
    )
    verification: Verification
    notes: str
    runtime: ModelRuntimeInfo

    @classmethod
    def from_domain(cls, definition: ModelDefinition, runtime: ModelRuntime) -> "ModelInfo":
        return cls(
            id=definition.id,
            name=definition.name,
            family=definition.family,
            profile=definition.profile,
            variant=definition.variant,
            source=definition.source,
            license=definition.license,
            estimated_memory_bytes=definition.estimated_memory_bytes,
            target_capabilities=list(definition.target_capabilities),
            verification=definition.verification,
            notes=definition.notes,
            runtime=ModelRuntimeInfo(status=runtime.status, detail=runtime.detail),
        )


class ModelsResponse(BaseModel):
    """Mirror of `ModelsResponse` in `frontend/src/types/api.ts`."""

    models: list[ModelInfo]
    simulated_engine_available: bool = Field(
        description="Development-only simulated engine can run edits when no model is installed."
    )
