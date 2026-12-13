from typing import Literal

from pydantic import BaseModel, Field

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


class ModelRuntimeInfo(BaseModel):
    """`ModelRuntimeInfo` contract (ADR 0008: types generated from the OpenAPI schema)."""

    status: RuntimeStatus
    detail: str | None


class ParameterSpecInfo(BaseModel):
    """`ParameterSpecInfo` contract (ADR 0008: types generated from the OpenAPI schema) (B-02).

    `adjustable=false`: the engine pins the parameter (distilled model); the UI hides the
    control and keeps whatever value the user had.
    """

    key: Literal["steps", "guidance"]
    min: float
    max: float
    default: float
    step: float
    adjustable: bool

    @classmethod
    def from_domain(cls, spec: ParameterSpec) -> "ParameterSpecInfo":
        return cls(
            key=spec.key,
            min=spec.min,
            max=spec.max,
            default=spec.default,
            step=spec.step,
            adjustable=spec.adjustable,
        )


class EngineSpecInfo(BaseModel):
    """`EngineSpecInfo` contract (ADR 0008: types generated from the OpenAPI schema).

    `null` = unknown/unverified. Replaces the provisional frontend limits for verified
    engines (B-01/B-02).
    """

    max_prompt_tokens: int | None
    max_megapixels: float | None
    dimension_multiple: int | None
    parameters: list[ParameterSpecInfo]

    @classmethod
    def from_domain(cls, spec: EngineSpec) -> "EngineSpecInfo":
        return cls(
            max_prompt_tokens=spec.max_prompt_tokens,
            max_megapixels=spec.max_megapixels,
            dimension_multiple=spec.dimension_multiple,
            parameters=[ParameterSpecInfo.from_domain(p) for p in spec.parameters],
        )


class ModelInfo(BaseModel):
    """`ModelInfo` contract (ADR 0008: types generated from the OpenAPI schema).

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
    engine_spec: EngineSpecInfo | None = Field(
        description="Parameters and limits this engine accepts (B-02); null = provisional UI."
    )
    cloud: bool = Field(
        default=False,
        description="Runs on a remote provider: choosing it sends the image off the machine.",
    )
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
            engine_spec=(
                EngineSpecInfo.from_domain(definition.engine_spec)
                if definition.engine_spec
                else None
            ),
            cloud=definition.cloud,
            runtime=ModelRuntimeInfo(status=runtime.status, detail=runtime.detail),
        )


class ModelsResponse(BaseModel):
    """`ModelsResponse` contract (ADR 0008: types generated from the OpenAPI schema)."""

    models: list[ModelInfo]
    simulated_engine_available: bool = Field(
        description="Development-only simulated engine can run edits when no model is installed."
    )
