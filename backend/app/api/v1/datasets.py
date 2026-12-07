import asyncio
from typing import Annotated

from fastapi import APIRouter, File, Form, Query, UploadFile, status

from app.api.deps import DatabaseDep, FileStoreDep, SettingsDep
from app.domain.datasets import DatasetMode
from app.schemas.datasets import (
    DatasetCreate,
    DatasetItemResponse,
    DatasetItemsPage,
    DatasetPage,
    DatasetResponse,
    ExportResult,
)
from app.schemas.jobs import DeletionResult, error_responses
from app.services.datasets import (
    ImageUpload,
    add_item,
    create_dataset,
    delete_dataset,
    delete_item,
    export_dataset,
    read_dataset,
    read_dataset_items,
    read_datasets,
)

router = APIRouter(prefix="/datasets", tags=["datasets"])

NOT_FOUND = error_responses({status.HTTP_404_NOT_FOUND: "Dataset not found"})
ITEM_ERRORS = error_responses(
    {
        status.HTTP_404_NOT_FOUND: "Dataset not found",
        status.HTTP_413_CONTENT_TOO_LARGE: "File too large",
        status.HTTP_422_UNPROCESSABLE_CONTENT: "Invalid input",
    }
)


# Sync endpoints: SQLite reads run in FastAPI's threadpool.
@router.get("", response_model=DatasetPage)
def list_datasets_endpoint(
    db: DatabaseDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 24,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DatasetPage:
    """Datasets, newest first."""
    return read_datasets(db, limit=limit, offset=offset)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=DatasetResponse,
    responses=error_responses({status.HTTP_422_UNPROCESSABLE_CONTENT: "Invalid input"}),
)
def post_dataset(request: DatasetCreate, db: DatabaseDep) -> DatasetResponse:
    """Creates an empty dataset."""
    return create_dataset(
        db, name=request.name, mode=DatasetMode(request.mode), notes=request.notes
    )


@router.get("/{dataset_id}", response_model=DatasetResponse, responses=NOT_FOUND)
def get_dataset_endpoint(dataset_id: str, db: DatabaseDep) -> DatasetResponse:
    return read_dataset(db, dataset_id)


@router.delete("/{dataset_id}", response_model=DeletionResult, responses=NOT_FOUND)
def delete_dataset_endpoint(
    dataset_id: str, db: DatabaseDep, files: FileStoreDep
) -> DeletionResult:
    """Deletes the dataset with its items, their files and the mflux export."""
    deleted = delete_dataset(db, files, dataset_id)
    return DeletionResult(deleted=deleted)


@router.get("/{dataset_id}/items", response_model=DatasetItemsPage, responses=NOT_FOUND)
def list_dataset_items_endpoint(
    dataset_id: str,
    db: DatabaseDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 24,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DatasetItemsPage:
    """Items of a dataset, in position order."""
    return read_dataset_items(db, dataset_id, limit=limit, offset=offset)


@router.post(
    "/{dataset_id}/items",
    status_code=status.HTTP_201_CREATED,
    response_model=DatasetItemResponse,
    responses=ITEM_ERRORS,
)
async def post_dataset_item(
    dataset_id: str,
    image: Annotated[UploadFile, File(description="Target image: PNG, JPEG, WebP or AVIF")],
    caption: Annotated[str, Form()],
    db: DatabaseDep,
    files: FileStoreDep,
    settings: SettingsDep,
    context: Annotated[
        UploadFile | None, File(description="Context image, required in edit datasets")
    ] = None,
) -> DatasetItemResponse:
    """Adds an image (and, in edit datasets, its context image) with its caption."""
    # Read one byte past the limit to detect oversized files without loading arbitrary sizes.
    target = ImageUpload(await image.read(settings.max_upload_bytes + 1), image.filename)
    context_upload: ImageUpload | None = None
    if context is not None:
        context_upload = ImageUpload(
            await context.read(settings.max_upload_bytes + 1), context.filename
        )

    # Pillow and disk are blocking: run the service off the event loop.
    return await asyncio.to_thread(
        add_item,
        db,
        files,
        settings,
        dataset_id,
        target=target,
        context=context_upload,
        caption=caption,
    )


@router.delete(
    "/{dataset_id}/items/{item_id}",
    response_model=DeletionResult,
    responses=NOT_FOUND,
)
def delete_dataset_item_endpoint(
    dataset_id: str, item_id: str, db: DatabaseDep, files: FileStoreDep
) -> DeletionResult:
    deleted = delete_item(db, files, dataset_id, item_id)
    return DeletionResult(deleted=deleted)


@router.post(
    "/{dataset_id}/export",
    response_model=ExportResult,
    responses=error_responses(
        {
            status.HTTP_404_NOT_FOUND: "Dataset not found",
            status.HTTP_422_UNPROCESSABLE_CONTENT: "Invalid input",
        }
    ),
)
def export_dataset_endpoint(dataset_id: str, db: DatabaseDep, files: FileStoreDep) -> ExportResult:
    """Writes the mflux training layout under `storage/dataset_exports/{id}/`."""
    return export_dataset(db, files, dataset_id)
