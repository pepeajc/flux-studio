"""Datasets for LoRA training (plan §6, phase 6). No framework imports.

A dataset mirrors one of mflux's two layouts (docs/research/lora-training.md §2):
txt2img pairs (image + caption) or edit triplets (context image, target image and
the instruction as caption).
"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class DatasetMode(StrEnum):
    TXT2IMG = "txt2img"
    EDIT = "edit"


@dataclass(frozen=True, slots=True)
class Dataset:
    id: str
    name: str
    mode: DatasetMode
    created_at: datetime
    updated_at: datetime
    notes: str | None = None
    # Filled by the repository; not stored in its own column.
    item_count: int = 0


@dataclass(frozen=True, slots=True)
class DatasetItem:
    id: str
    dataset_id: str
    # 1-based order inside the dataset; export uses it as the `NN` prefix of mflux.
    position: int
    # txt2img: the prompt of the image. edit: the instruction of the edit.
    caption: str
    # edit mode: the context/reference image (NN_in.png). None in txt2img.
    context_asset_id: str | None
    context_thumbnail_id: str | None
    # The image the model must produce (NN.png / NN_out.png).
    target_asset_id: str
    target_thumbnail_id: str
    created_at: datetime
