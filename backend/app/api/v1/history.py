from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import DatabaseDep
from app.schemas.jobs import GenerationResponse, HistoryPage, error_responses
from app.services.generations import read_generation, read_history

router = APIRouter(prefix="/history", tags=["history"])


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
