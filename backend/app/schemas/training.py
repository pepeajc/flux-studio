"""Contracts for training runs and LoRA adapters (phase 6).

Published in the OpenAPI schema that drives the generated TypeScript types (ADR 0008).
"""

import json
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.domain.datasets import DatasetMode
from app.domain.jobs import Job
from app.domain.training import LoraAdapter, TrainingRun
from app.schemas.jobs import MAX_SEED, JobResponse

# Recipe limits. Defaults mirror the verified benchmarks (docs/research/benchmarks/
# 2026-12-06-lora-train-fase-{a,b}.md). 1024 fits too (same ~11.5 GB peak) but is 3-4.5x slower
# (2026-12-08-lora-train-1024.md), so 512 stays the default.
DEFAULT_RANK = 16
MAX_RANK = 128
DEFAULT_LEARNING_RATE = 1e-4
DEFAULT_NUM_EPOCHS = 100
MAX_NUM_EPOCHS = 2000
DEFAULT_BATCH_SIZE = 1
MAX_BATCH_SIZE = 8
DEFAULT_MAX_RESOLUTION = 512
MAX_MAX_RESOLUTION = 1024
DEFAULT_SAVE_FREQUENCY = 50
MAX_SAVE_FREQUENCY = 1000


class TrainableBaseInfo(BaseModel):
    """A base model `mflux-train` can fine-tune. `installed`: local weights present."""

    id: str
    label: str
    hf_repo: str
    revision: str
    license: str
    supports_edit: bool
    installed: bool


class TrainingCreate(BaseModel):
    """Launch a LoRA training run over an exported dataset."""

    dataset_id: str
    base_model: str
    rank: int = Field(default=DEFAULT_RANK, ge=1, le=MAX_RANK)
    learning_rate: float = Field(default=DEFAULT_LEARNING_RATE, gt=0, le=1)
    num_epochs: int = Field(default=DEFAULT_NUM_EPOCHS, ge=1, le=MAX_NUM_EPOCHS)
    batch_size: int = Field(default=DEFAULT_BATCH_SIZE, ge=1, le=MAX_BATCH_SIZE)
    # Largest side of the training images (mflux `max_resolution`).
    max_resolution: int = Field(default=DEFAULT_MAX_RESOLUTION, ge=256, le=MAX_MAX_RESOLUTION)
    seed: int | None = Field(default=None, ge=0, le=MAX_SEED)
    # Steps between resumable checkpoints (mflux `checkpoint.save_frequency`).
    save_frequency: int = Field(default=DEFAULT_SAVE_FREQUENCY, ge=1, le=MAX_SAVE_FREQUENCY)


class CheckpointInfo(BaseModel):
    """The latest resumable checkpoint of a run (mflux `NNNNNNN_checkpoint.zip`)."""

    step: int


class LoraAdapterInfo(BaseModel):
    """The adapter a completed run produced, tied to an exact base revision (plan §7)."""

    id: str
    base_model: str
    base_revision: str
    mode: DatasetMode
    rank: int
    size_bytes: int
    license: str
    created_at: datetime

    @classmethod
    def from_domain(cls, adapter: LoraAdapter) -> "LoraAdapterInfo":
        return cls(
            id=adapter.id,
            base_model=adapter.base_model,
            base_revision=adapter.base_revision,
            mode=adapter.mode,
            rank=adapter.rank,
            size_bytes=adapter.size_bytes,
            license=adapter.license,
            created_at=adapter.created_at,
        )


class LoraSummary(LoraAdapterInfo):
    """An adapter the editor can apply (`GET /loras`): where it came from and which engine
    runs it. `engine_id` is the catalog id of the only compatible engine (ADR 0011)."""

    run_id: str
    dataset_name: str
    base_label: str
    engine_id: str
    engine_installed: bool


class TrainingResponse(BaseModel):
    """One training run with its live job state and outcome."""

    id: str
    job: JobResponse
    dataset_id: str
    mode: DatasetMode
    base_model: str
    base_revision: str
    rank: int
    learning_rate: float
    num_epochs: int
    batch_size: int
    max_resolution: int
    seed: int
    save_frequency: int
    created_at: datetime
    updated_at: datetime
    latest_checkpoint: CheckpointInfo | None
    adapter: LoraAdapterInfo | None

    @classmethod
    def from_domain(
        cls,
        run: TrainingRun,
        job: Job,
        adapter: LoraAdapter | None,
        checkpoint_step: int | None,
    ) -> "TrainingResponse":
        recipe = _parse_recipe(run.config_json)
        return cls(
            id=run.id,
            job=JobResponse.from_domain(job),
            dataset_id=run.dataset_id,
            mode=run.mode,
            base_model=run.base_model,
            base_revision=run.base_revision,
            rank=recipe["rank"],
            learning_rate=recipe["learning_rate"],
            num_epochs=recipe["num_epochs"],
            batch_size=recipe["batch_size"],
            max_resolution=recipe["max_resolution"],
            seed=recipe["seed"],
            save_frequency=recipe["save_frequency"],
            created_at=run.created_at,
            updated_at=run.updated_at,
            latest_checkpoint=CheckpointInfo(step=checkpoint_step) if checkpoint_step else None,
            adapter=LoraAdapterInfo.from_domain(adapter) if adapter else None,
        )


def _parse_recipe(config_json: str) -> dict[str, Any]:
    """The user-facing knobs of a run, read back from its stored mflux config."""
    config = json.loads(config_json)
    loop = config["training_loop"]
    optimizer = config["optimizer"]
    checkpoint = config["checkpoint"]
    return {
        "rank": int(config["lora_layers"]["targets"][0]["rank"]),
        "learning_rate": float(optimizer["learning_rate"]),
        "num_epochs": int(loop["num_epochs"]),
        "batch_size": int(loop["batch_size"]),
        "max_resolution": int(config["max_resolution"]),
        "seed": int(config["seed"]),
        "save_frequency": int(checkpoint["save_frequency"]),
    }


class TrainingPage(BaseModel):
    items: list[TrainingResponse]
    total: int
    limit: int
    offset: int
