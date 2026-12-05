from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import DatabaseDep, FileStoreDep
from app.schemas.jobs import DeletionResult, GenerationResponse, HistoryPage, error_responses
from app.services.generations import clear_history, delete_generation, read_generation, read_history

router = APIRouter(prefix="/history", tags=["history"])

DELETION_ERRORS = error_responses(
    {
        status.HTTP_404_NOT_FOUND: "Generation not found",
        status.HTTP_409_CONFLICT: "A job is queued or running",
    }
)


# Sync endpoints: SQLite reads run in FastAPI's threadpool.
@router.get("", response_model=HistoryPage)
def list_history(
    db: DatabaseDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 24,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> HistoryPage:
    """Generations, newest first, including failed and cancelled ones."""
    return read_history(db, limit=limit, offset=offset)


@router.get(
    "/{generation_id}",
    response_model=GenerationResponse,
    responses=error_responses({status.HTTP_404_NOT_FOUND: "Generation not found"}),
)
def get_history_item(generation_id: str, db: DatabaseDep) -> GenerationResponse:
    return read_generation(db, generation_id)


# Sync endpoints: SQLite and disk deletions run in FastAPI's threadpool.
@router.delete(
    "/{generation_id}",
    response_model=DeletionResult,
    responses=DELETION_ERRORS,
)
def delete_history_item(generation_id: str, db: DatabaseDep, files: FileStoreDep) -> DeletionResult:
    """Deletes one generation: its job row and its input/output/thumbnail files."""
    deleted = delete_generation(db, files, generation_id)
    return DeletionResult(deleted=deleted)


@router.delete("", response_model=DeletionResult, responses=DELETION_ERRORS)
def clear_history_items(db: DatabaseDep, files: FileStoreDep) -> DeletionResult:
    """Deletes every finished generation (completed, failed or cancelled) and their files."""
    return DeletionResult(deleted=clear_history(db, files))
