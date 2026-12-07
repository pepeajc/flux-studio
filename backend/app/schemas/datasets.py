"""Contracts for datasets (phase 6).

Published in the OpenAPI schema that drives the generated TypeScript types (ADR 0008).
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.domain.datasets import Dataset, DatasetItem, DatasetMode
from app.domain.jobs import Asset
from app.schemas.jobs import AssetInfo

MAX_NAME_LENGTH = 80
MAX_NOTES_LENGTH = 500
MAX_CAPTION_LENGTH = 1000

DatasetModeLiteral = Literal["txt2img", "edit"]


class DatasetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)
    mode: DatasetModeLiteral
    notes: str | None = Field(default=None, max_length=MAX_NOTES_LENGTH)


class DatasetResponse(BaseModel):
    id: str
    name: str
    mode: DatasetMode
    notes: str | None
    item_count: int
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_domain(cls, dataset: Dataset) -> "DatasetResponse":
        return cls(
            id=dataset.id,
            name=dataset.name,
            mode=dataset.mode,
            notes=dataset.notes,
            item_count=dataset.item_count,
            created_at=dataset.created_at,
            updated_at=dataset.updated_at,
        )


class DatasetPage(BaseModel):
    items: list[DatasetResponse]
    total: int
    limit: int
    offset: int


class DatasetItemResponse(BaseModel):
    """An image (plus its context image in edit mode) with its caption."""

    id: str
    position: int
    caption: str
    created_at: datetime
    context: AssetInfo | None
    context_thumbnail: AssetInfo | None
    target: AssetInfo
    target_thumbnail: AssetInfo

    @classmethod
    def from_domain(
        cls,
        item: DatasetItem,
        *,
        context: Asset | None,
        context_thumbnail: Asset | None,
        target: Asset,
        target_thumbnail: Asset,
    ) -> "DatasetItemResponse":
        return cls(
            id=item.id,
            position=item.position,
            caption=item.caption,
            created_at=item.created_at,
            context=AssetInfo.from_domain(context) if context else None,
            context_thumbnail=(
                AssetInfo.from_domain(context_thumbnail) if context_thumbnail else None
            ),
            target=AssetInfo.from_domain(target),
            target_thumbnail=AssetInfo.from_domain(target_thumbnail),
        )


class DatasetItemsPage(BaseModel):
    items: list[DatasetItemResponse]
    total: int
    limit: int
    offset: int


class ExportResult(BaseModel):
    """How many items were written to the mflux layout for training."""

    dataset_id: str
    mode: DatasetMode
    items: int
