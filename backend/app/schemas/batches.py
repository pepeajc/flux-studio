"""Contracts for presets and batches (B-40, ADR 0019). ContentCreator consumes them: change them
additively only."""

from datetime import datetime
from typing import cast

from pydantic import BaseModel, Field

from app.domain.batches import (
    Batch,
    BatchItemStatus,
    BatchStatus,
    Preset,
    PresetSnapshot,
    Treatment,
)
from app.domain.jobs import ErrorKind
from app.schemas.effects import GenerationEffectSchema
from app.schemas.jobs import CameraAngle

MAX_PRESET_NAME = 60
MAX_BATCH_IMAGES = 50
MAX_EXTERNAL_REF = 200
MAX_BATCH_LABEL = 120
MAX_BATCH_SOURCE = 60


class TreatmentSchema(BaseModel):
    """What is done to an image: a camera angle, a colour effect, or both.

    A spotlight of the effect without `x`/`y` goes on the main face of each image.
    """

    angle: CameraAngle | None = None
    effect: GenerationEffectSchema | None = None

    def to_domain(self) -> Treatment:
        return Treatment(angle=self.angle, effect=self.effect.to_domain() if self.effect else None)

    @classmethod
    def from_domain(cls, treatment: Treatment) -> "TreatmentSchema":
        return cls(
            angle=cast(CameraAngle | None, treatment.angle),
            effect=GenerationEffectSchema.from_domain(treatment.effect)
            if treatment.effect
            else None,
        )


class PresetBody(TreatmentSchema):
    """`POST /presets` and `PUT /presets/{id}`. At least one of `angle` and `effect`."""

    name: str = Field(min_length=1, max_length=MAX_PRESET_NAME)


class PresetResponse(TreatmentSchema):
    id: str
    name: str
    # The angle engine takes minutes per image on the M4; the UI warns about it.
    uses_angle_engine: bool
    estimated_seconds_per_image: int
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_preset(cls, preset: Preset) -> "PresetResponse":
        base = TreatmentSchema.from_domain(preset.treatment)
        return cls(
            id=preset.id,
            name=preset.name,
            angle=base.angle,
            effect=base.effect,
            uses_angle_engine=preset.treatment.uses_angle_engine,
            estimated_seconds_per_image=preset.treatment.estimated_seconds_per_image,
            created_at=preset.created_at,
            updated_at=preset.updated_at,
        )


class PresetSnapshotSchema(TreatmentSchema):
    """Copy of the preset a batch was created with; editing or deleting the preset keeps it."""

    preset_id: str
    name: str
    uses_angle_engine: bool
    estimated_seconds_per_image: int

    @classmethod
    def from_snapshot(cls, snapshot: PresetSnapshot) -> "PresetSnapshotSchema":
        base = TreatmentSchema.from_domain(snapshot.treatment)
        return cls(
            preset_id=snapshot.preset_id,
            name=snapshot.name,
            angle=base.angle,
            effect=base.effect,
            uses_angle_engine=snapshot.treatment.uses_angle_engine,
            estimated_seconds_per_image=snapshot.treatment.estimated_seconds_per_image,
        )


class BatchItemResponse(BaseModel):
    id: str
    position: int
    # The image's id in the client (ContentCreator), returned as sent.
    external_ref: str
    status: BatchItemStatus
    # Engine progress, when the engine reports steps (the angle engine does).
    step: int | None
    total_steps: int | None
    error_kind: ErrorKind | None
    error_message: str | None
    input_asset_id: str
    input_thumbnail_id: str
    # Download the result with `GET /assets/{output_asset_id}`.
    output_asset_id: str | None
    output_thumbnail_id: str | None
    # Set when the image went through the angle engine; it is also in the history.
    generation_id: str | None
    # Set when a rerun replaced the batch's preset for this image only.
    override: TreatmentSchema | None
    updated_at: datetime


class BatchResponse(BaseModel):
    id: str
    label: str | None
    source: str | None
    status: BatchStatus
    preset: PresetSnapshotSchema
    total: int
    done: int
    failed: int
    # Rough estimate on the M4 from the per-image figures; null once nothing is left.
    estimated_seconds_remaining: int | None
    # Path of the batch screen; the client joins it to Flux Studio's URL.
    editor_path: str
    items: list[BatchItemResponse]
    created_at: datetime
    finished_at: datetime | None

    @staticmethod
    def editor_path_for(batch: Batch) -> str:
        return f"/lotes/{batch.id}"


class BatchPage(BaseModel):
    items: list[BatchResponse]
    total: int
    limit: int
    offset: int
