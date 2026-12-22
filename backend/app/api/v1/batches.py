from typing import Annotated

from fastapi import APIRouter, Body, File, Form, Query, UploadFile, status

from app.api.deps import (
    DatabaseDep,
    FileStoreDep,
    JobManagerDep,
    ProvidersDep,
    SettingsDep,
)
from app.core.errors import InvalidInputError
from app.schemas.batches import (
    MAX_BATCH_IMAGES,
    MAX_BATCH_LABEL,
    MAX_BATCH_SOURCE,
    BatchItemResponse,
    BatchPage,
    BatchResponse,
    TreatmentSchema,
)
from app.schemas.jobs import DeletionResult, error_responses
from app.services.batches import (
    BatchImage,
    cancel_batch,
    create_batch,
    delete_batch,
    parse_refs,
    read_batch,
    read_batches,
    rerun_item,
)

router = APIRouter(prefix="/batches", tags=["batches"])

NOT_FOUND = {status.HTTP_404_NOT_FOUND: "Unknown batch"}


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=BatchResponse,
    responses=error_responses(
        {
            status.HTTP_404_NOT_FOUND: "Unknown preset",
            status.HTTP_409_CONFLICT: "The preset uses the angle engine and it is not installed",
            status.HTTP_413_CONTENT_TOO_LARGE: "An image is too large (the message names it)",
            status.HTTP_422_UNPROCESSABLE_CONTENT: (
                "`refs` does not match `images`, or an image cannot be read (the message names it)"
            ),
        }
    ),
)
async def post_batch(
    preset_id: Annotated[str, Form(description="Id from GET /presets")],
    images: Annotated[
        list[UploadFile], File(description=f"PNG, JPEG, WebP or AVIF; 1 to {MAX_BATCH_IMAGES}")
    ],
    refs: Annotated[
        str,
        Form(
            description=(
                "JSON list of the client's id for each image, same order and length as "
                "`images`; each one 1-200 characters"
            )
        ),
    ],
    settings: SettingsDep,
    db: DatabaseDep,
    files: FileStoreDep,
    providers: ProvidersDep,
    manager: JobManagerDep,
    label: Annotated[str | None, Form(max_length=MAX_BATCH_LABEL)] = None,
    source: Annotated[
        str | None, Form(max_length=MAX_BATCH_SOURCE, description="e.g. `contentcreator`")
    ] = None,
) -> BatchResponse:
    """Queues every image with a copy of the preset. Poll `GET /batches/{id}` for the state and
    download each result with `GET /assets/{output_asset_id}`."""
    if len(images) > MAX_BATCH_IMAGES:
        raise InvalidInputError(f"Un lote admite como mucho {MAX_BATCH_IMAGES} imágenes.")
    external_refs = parse_refs(refs, len(images))
    uploads: list[BatchImage] = []
    for image, ref in zip(images, external_refs, strict=True):
        # Read one byte past the limit to detect oversized files without loading arbitrary sizes.
        data = await image.read(settings.max_upload_bytes + 1)
        uploads.append(BatchImage(data=data, filename=image.filename, external_ref=ref))
    return await create_batch(
        preset_id,
        uploads,
        label,
        source,
        settings=settings,
        db=db,
        files=files,
        providers=providers,
        manager=manager,
    )


@router.get("", response_model=BatchPage)
async def list_batches(
    db: DatabaseDep,
    manager: JobManagerDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> BatchPage:
    """Batches, newest first, with the state of each image."""
    return await read_batches(db, manager, limit, offset)


@router.get("/{batch_id}", response_model=BatchResponse, responses=error_responses(NOT_FOUND))
async def get_batch(batch_id: str, db: DatabaseDep, manager: JobManagerDep) -> BatchResponse:
    return await read_batch(db, manager, batch_id)


@router.post(
    "/{batch_id}/cancel",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=BatchResponse,
    responses=error_responses(NOT_FOUND),
)
async def post_cancel(batch_id: str, db: DatabaseDep, manager: JobManagerDep) -> BatchResponse:
    """Cancels the queued images; the running one stops at its next checkpoint."""
    return await cancel_batch(db, manager, batch_id)


@router.post(
    "/{batch_id}/items/{item_id}/rerun",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=BatchItemResponse,
    responses=error_responses(
        {
            status.HTTP_404_NOT_FOUND: "Unknown batch, image or palette",
            status.HTTP_409_CONFLICT: "The image is still running, or no angle engine",
        }
    ),
)
async def post_rerun(
    batch_id: str,
    item_id: str,
    db: DatabaseDep,
    files: FileStoreDep,
    providers: ProvidersDep,
    manager: JobManagerDep,
    body: Annotated[TreatmentSchema | None, Body()] = None,
) -> BatchItemResponse:
    """Runs one image again. `{angle?, effect?}` replaces the preset for this image only; no
    body (or an empty one) uses the batch's preset. The new result replaces the previous one."""
    return await rerun_item(
        batch_id, item_id, body, db=db, files=files, providers=providers, manager=manager
    )


@router.delete(
    "/{batch_id}",
    response_model=DeletionResult,
    responses=error_responses({**NOT_FOUND, status.HTTP_409_CONFLICT: "The batch is running"}),
)
def remove_batch(batch_id: str, db: DatabaseDep, files: FileStoreDep) -> DeletionResult:
    """Deletes the batch with its images, results and the history entries of its angle edits."""
    return DeletionResult(deleted=delete_batch(db, files, batch_id))
