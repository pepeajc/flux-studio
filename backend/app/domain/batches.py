"""Presets and batches for ContentCreator (B-40, ADR 0019). No framework imports.

A preset is a named `angle?` + `effect?`. A batch is N uploaded images that each get a copy of
one preset; every image is one job in the single queue. The batch's and the items' status are
derived from their jobs, so there is no second state machine to keep in step.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from app.domain.jobs import GenerationEffect, Job, JobStatus

# Seconds one image takes on the M4. With an angle: 14 real edits of 0.6-1 MP averaged ~23 min
# before B-42, which measured 35 % less time on the benchmark photo (507 s); 900 s is that saving
# applied to the average, still to be confirmed with real batches. Without one: the colour effect
# with a spotlight and subject protection took 0.2-1.4 s per photo up to 2048 px (2026-12-22),
# rounded up to cover storing the PNG and its thumbnail.
ANGLE_SECONDS_PER_IMAGE = 900
EFFECT_SECONDS_PER_IMAGE = 2


@dataclass(frozen=True, slots=True)
class Treatment:
    """What is done to one image: a camera angle, a colour effect, or both."""

    angle: str | None = None
    effect: GenerationEffect | None = None

    @property
    def uses_angle_engine(self) -> bool:
        return self.angle is not None

    @property
    def estimated_seconds_per_image(self) -> int:
        return ANGLE_SECONDS_PER_IMAGE if self.angle else EFFECT_SECONDS_PER_IMAGE


@dataclass(frozen=True, slots=True)
class Preset:
    id: str
    name: str
    treatment: Treatment
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class PresetSnapshot:
    """The preset as it was when a batch was created; editing the preset does not change it."""

    preset_id: str
    name: str
    treatment: Treatment


class BatchStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    # Finished with some images completed and others failed or cancelled.
    PARTIAL = "partial"
    FAILED = "failed"
    CANCELLED = "cancelled"


class BatchItemStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


def item_status(job: JobStatus) -> BatchItemStatus:
    """Every in-between job state (preparing, loading, running, saving) reads as running."""
    if job is JobStatus.QUEUED:
        return BatchItemStatus.QUEUED
    if job is JobStatus.COMPLETED:
        return BatchItemStatus.COMPLETED
    if job is JobStatus.FAILED:
        return BatchItemStatus.FAILED
    if job is JobStatus.CANCELLED:
        return BatchItemStatus.CANCELLED
    return BatchItemStatus.RUNNING


def batch_status(items: list[BatchItemStatus]) -> BatchStatus:
    if not items or all(s is BatchItemStatus.QUEUED for s in items):
        return BatchStatus.QUEUED
    if any(s in (BatchItemStatus.QUEUED, BatchItemStatus.RUNNING) for s in items):
        return BatchStatus.RUNNING
    if all(s is BatchItemStatus.COMPLETED for s in items):
        return BatchStatus.COMPLETED
    if any(s is BatchItemStatus.COMPLETED for s in items):
        return BatchStatus.PARTIAL
    if any(s is BatchItemStatus.FAILED for s in items):
        return BatchStatus.FAILED
    return BatchStatus.CANCELLED


@dataclass(slots=True)
class BatchItem:
    id: str
    batch_id: str
    position: int
    external_ref: str
    # The job of the latest run; a rerun points the item at a new job.
    job_id: str
    input_asset_id: str
    input_thumbnail_id: str
    created_at: datetime
    updated_at: datetime
    output_asset_id: str | None = None
    output_thumbnail_id: str | None = None
    # Set when the run went through the angle engine (it is also in the history).
    generation_id: str | None = None
    # Set by a rerun that replaced the preset for this image only.
    override: Treatment | None = None


@dataclass(frozen=True, slots=True)
class Batch:
    id: str
    label: str | None
    source: str | None
    preset: PresetSnapshot
    created_at: datetime


def effective_treatment(batch: Batch, item: BatchItem) -> Treatment:
    return item.override if item.override is not None else batch.preset.treatment


def remaining_seconds(treatment: Treatment, job: Job) -> int:
    """Estimate for one unfinished image: what is left of its run, if the engine reports it."""
    full = treatment.estimated_seconds_per_image
    if job.status is JobStatus.QUEUED or not job.step or not job.total_steps:
        return full
    return round(full * max(0.0, 1 - job.step / job.total_steps))
