"""Training runs and LoRA adapters (plan §6-§7, phase 6). No framework imports.

A TrainingRun is one launch of `mflux-train` over a dataset: the exact recipe (config JSON),
the base model with its verified Hugging Face revision, and the job that tracks progress.
A completed run registers a LoraAdapter: the extracted `.safetensors` plus the base model
and revision it must be applied to (plan §7: adapters are tied to an exact base revision).
"""

from dataclasses import dataclass
from datetime import datetime

from app.domain.datasets import DatasetMode


@dataclass(frozen=True, slots=True)
class TrainableBase:
    """A base model `mflux-train` can fine-tune, with facts verified against HF (plan §7).

    `revision` was checked against the Hugging Face API (2026-12-07) and matches the local
    weights in `models/` (the `.cache/huggingface/trees/<revision>.json` name).
    """

    id: str
    label: str
    # mflux model id for the training config ("model" key).
    mflux_model: str
    hf_repo: str
    revision: str
    license: str
    supports_edit: bool
    # Timestep count of the base model (the config's "steps" key; klein-4B is distilled to 4).
    timestep_steps: int
    guidance: float
    # Directory name under `models/` and the file whose presence means the weights are there.
    weights_dir: str
    weights_marker: str


TRAINABLE_BASES: tuple[TrainableBase, ...] = (
    TrainableBase(
        id="flux2-klein-4b",
        label="FLUX.2 Klein 4B (destilado)",
        mflux_model="flux2-klein-4b",
        hf_repo="black-forest-labs/FLUX.2-klein-4B",
        revision="e7b7dc27f91deacad38e78976d1f2b499d76a294",
        license="Apache 2.0",
        supports_edit=False,
        timestep_steps=4,
        guidance=1.0,
        weights_dir="FLUX.2-klein-4B",
        weights_marker="flux-2-klein-4b.safetensors",
    ),
    TrainableBase(
        id="flux2-klein-base-4b",
        label="FLUX.2 Klein Base 4B",
        mflux_model="flux2-klein-base-4b",
        hf_repo="black-forest-labs/FLUX.2-klein-base-4B",
        revision="a3b4f4849157f664bdbc776fd7453c2783562f4d",
        license="Apache 2.0",
        supports_edit=True,
        timestep_steps=50,
        guidance=1.0,
        weights_dir="FLUX.2-klein-base-4B",
        weights_marker="flux-2-klein-base-4b.safetensors",
    ),
)

# Verified against the benchmarks (docs/research/benchmarks/2026-12-06-lora-train-fase-{a,b}.md):
# both bases trained at 512 with q8, gradient checkpointing, low_ram and a 2 GB MLX cache,
# ~11.6 GB peak, no swap.
LORA_TARGETS: tuple[dict[str, object], ...] = (
    {"module_path": "transformer_blocks.{block}.attn.to_q", "blocks": {"start": 0, "end": 5}},
    {"module_path": "transformer_blocks.{block}.attn.to_k", "blocks": {"start": 0, "end": 5}},
    {"module_path": "transformer_blocks.{block}.attn.to_v", "blocks": {"start": 0, "end": 5}},
    {"module_path": "transformer_blocks.{block}.attn.to_out", "blocks": {"start": 0, "end": 5}},
    {
        "module_path": "single_transformer_blocks.{block}.attn.to_qkv_mlp_proj",
        "blocks": {"start": 0, "end": 20},
    },
    {
        "module_path": "single_transformer_blocks.{block}.attn.to_out",
        "blocks": {"start": 0, "end": 20},
    },
)


def get_trainable_base(base_id: str) -> TrainableBase | None:
    return next((base for base in TRAINABLE_BASES if base.id == base_id), None)


@dataclass(frozen=True, slots=True)
class TrainingRun:
    id: str
    job_id: str
    dataset_id: str
    mode: DatasetMode
    base_model: str
    base_revision: str
    # The exact mflux config JSON the run was launched with (the recipe).
    config_json: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class LoraAdapter:
    id: str
    run_id: str
    base_model: str
    base_revision: str
    mode: DatasetMode
    rank: int
    rel_path: str
    size_bytes: int
    license: str
    created_at: datetime
