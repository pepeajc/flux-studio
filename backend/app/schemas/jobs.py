"""Contracts for jobs, generations, history and assets.

Published in the OpenAPI schema that drives the generated TypeScript types (ADR 0008).
"""

from datetime import datetime
from typing import Any, Literal, cast

from pydantic import BaseModel, Field

from app.domain.jobs import Asset, ErrorKind, Generation, Job, JobKind, JobStatus
from app.schemas.effects import GenerationEffectSchema

MAX_PROMPT_LENGTH = 1000
MAX_SEED = 2**32 - 1

ModelPreference = Literal["auto", "quality", "fast", "angles", "cloud"]
# Predefined camera angles of the angle engine (ADR 0013; keys of qwen_angles.ANGLES).
CameraAngle = Literal[
    "left45",
    "right45",
    "low30",
    "high30",
    "high60",
    "left45low30",
    "right45low30",
    "left45high30",
]


class ErrorInfo(BaseModel):
    kind: ErrorKind
    message: str


class ErrorResponse(BaseModel):
    """Body of every domain error (see app/core/errors.py)."""

    error: ErrorInfo


def error_responses(codes: dict[int, str]) -> dict[int | str, dict[str, Any]]:
    """OpenAPI `responses` for domain errors, e.g. `error_responses({404: "Not found"})`."""
    return {code: {"model": ErrorResponse, "description": text} for code, text in codes.items()}


class JobResponse(BaseModel):
    id: str
    kind: JobKind = JobKind.GENERATION
    status: JobStatus
    step: int | None
    total_steps: int | None
    error: ErrorInfo | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    @classmethod
    def from_domain(cls, job: Job) -> "JobResponse":
        return cls(
            id=job.id,
            kind=job.kind,
            status=job.status,
            step=job.step,
            total_steps=job.total_steps,
            error=ErrorInfo(kind=job.error.kind, message=job.error.message) if job.error else None,
            created_at=job.created_at,
            started_at=job.started_at,
            finished_at=job.finished_at,
        )


class GenerationParametersSchema(BaseModel):
    """PROVISIONAL ranges, mirroring frontend/src/modules/editor/parameters.ts (ADR 0005)."""

    seed: int | None = Field(default=None, ge=0, le=MAX_SEED)
    steps: int = Field(default=28, ge=1, le=100)
    guidance: float = Field(default=3.5, ge=0, le=10)


MAX_LORA_SCALE = 2.0


class GenerationLora(BaseModel):
    """A LoRA adapter applied to an edit (phase 6, ADR 0011). The adapter decides the engine."""

    adapter_id: str = Field(min_length=1, max_length=64)
    # 1.0 = as trained; 0 = no effect. mflux bakes `scale * delta` into the weights.
    scale: float = Field(default=1.0, ge=0, le=MAX_LORA_SCALE)


class AssetInfo(BaseModel):
    """Binary served at `GET /api/v1/assets/{id}` (`?download=true` to save it)."""

    id: str
    mime_type: str
    width: int
    height: int
    size_bytes: int
    filename: str

    @classmethod
    def from_domain(cls, asset: Asset) -> "AssetInfo":
        return cls(
            id=asset.id,
            mime_type=asset.mime_type,
            width=asset.width,
            height=asset.height,
            size_bytes=asset.size_bytes,
            filename=asset.filename,
        )


class EngineInfo(BaseModel):
    id: str
    name: str
    simulated: bool


class GenerationResponse(BaseModel):
    id: str
    prompt: str
    model_preference: ModelPreference
    parameters: GenerationParametersSchema
    seed_used: int | None
    engine: EngineInfo | None
    lora: GenerationLora | None = None
    angle: CameraAngle | None = None
    effect: GenerationEffectSchema | None = None
    duration_ms: int | None
    created_at: datetime
    job: JobResponse
    input: AssetInfo
    input_thumbnail: AssetInfo
    output: AssetInfo | None
    output_thumbnail: AssetInfo | None

    @classmethod
    def from_domain(
        cls, generation: Generation, job: Job, assets: dict[str, Asset]
    ) -> "GenerationResponse":
        def asset(asset_id: str | None) -> AssetInfo | None:
            found = assets.get(asset_id) if asset_id else None
            return AssetInfo.from_domain(found) if found else None

        input_asset = asset(generation.input_asset_id)
        input_thumbnail = asset(generation.input_thumbnail_id)
        if input_asset is None or input_thumbnail is None:
            raise ValueError(f"Generation {generation.id} is missing its input assets")

        engine = (
            EngineInfo(
                id=generation.engine_id,
                name=generation.engine_name or generation.engine_id,
                simulated=generation.simulated,
            )
            if generation.engine_id
            else None
        )
        p = generation.parameters
        return cls(
            id=generation.id,
            prompt=generation.prompt,
            model_preference=generation.model_preference,
            parameters=GenerationParametersSchema(seed=p.seed, steps=p.steps, guidance=p.guidance),
            seed_used=generation.seed_used,
            engine=engine,
            lora=GenerationLora(
                adapter_id=generation.lora_adapter_id, scale=generation.lora_scale or 0.0
            )
            if generation.lora_adapter_id
            else None,
            angle=cast(CameraAngle | None, generation.angle),
            effect=GenerationEffectSchema.from_domain(generation.effect)
            if generation.effect
            else None,
            duration_ms=generation.duration_ms,
            created_at=generation.created_at,
            job=JobResponse.from_domain(job),
            input=input_asset,
            input_thumbnail=input_thumbnail,
            output=asset(generation.output_asset_id),
            output_thumbnail=asset(generation.output_thumbnail_id),
        )


class DeletionResult(BaseModel):
    """How many generations a DELETE removed (with their jobs and asset files)."""

    deleted: int


class HistoryPage(BaseModel):
    items: list[GenerationResponse]
    total: int
    limit: int
    offset: int
