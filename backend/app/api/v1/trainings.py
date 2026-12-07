from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import DatabaseDep, FileStoreDep, JobManagerDep, ProvidersDep, SettingsDep
from app.schemas.jobs import DeletionResult, error_responses
from app.schemas.training import (
    TrainableBaseInfo,
    TrainingCreate,
    TrainingPage,
    TrainingResponse,
)
from app.services.training import (
    create_training,
    delete_training,
    read_trainable_bases,
    read_training,
    read_trainings,
    resume_training,
)

router = APIRouter(prefix="/trainings", tags=["trainings"])

NOT_FOUND = error_responses({status.HTTP_404_NOT_FOUND: "Training not found"})
NOT_FOUND_409 = error_responses(
    {
        status.HTTP_404_NOT_FOUND: "Training not found",
        status.HTTP_409_CONFLICT: "Run unfinished",
        status.HTTP_422_UNPROCESSABLE_CONTENT: "Invalid input",
    }
)
LAUNCH_ERRORS = error_responses(
    {
        status.HTTP_404_NOT_FOUND: "Dataset not found",
        status.HTTP_409_CONFLICT: "Weights not installed",
        status.HTTP_422_UNPROCESSABLE_CONTENT: "Invalid input",
    }
)


# Sync endpoints: SQLite reads and checkpoint scans run in FastAPI's threadpool.
@router.get("/bases", response_model=list[TrainableBaseInfo])
def get_trainable_bases(settings: SettingsDep) -> list[TrainableBaseInfo]:
    """Base models `mflux-train` can fine-tune, with their verified revision."""
    return read_trainable_bases(settings)


@router.get("", response_model=TrainingPage)
def list_trainings_endpoint(
    db: DatabaseDep,
    files: FileStoreDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 24,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TrainingPage:
    """Training runs, newest first."""
    return read_trainings(db, files, limit=limit, offset=offset)


@router.get("/{run_id}", response_model=TrainingResponse, responses=NOT_FOUND)
def get_training_endpoint(run_id: str, db: DatabaseDep, files: FileStoreDep) -> TrainingResponse:
    return read_training(db, files, run_id)


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=TrainingResponse,
    responses=LAUNCH_ERRORS,
)
async def post_training(
    request: TrainingCreate,
    db: DatabaseDep,
    files: FileStoreDep,
    settings: SettingsDep,
    providers: ProvidersDep,
    manager: JobManagerDep,
) -> TrainingResponse:
    """Queues a LoRA training run over a dataset. Follow it with `GET /jobs/{job.id}/events`."""
    return await create_training(db, files, settings, providers, manager, request)


@router.post(
    "/{run_id}/resume",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=TrainingResponse,
    responses=LAUNCH_ERRORS,
)
async def post_training_resume(
    run_id: str,
    db: DatabaseDep,
    files: FileStoreDep,
    settings: SettingsDep,
    providers: ProvidersDep,
    manager: JobManagerDep,
) -> TrainingResponse:
    """Continues a finished run from its latest checkpoint as a new run (same recipe)."""
    return await resume_training(db, files, settings, providers, manager, run_id)


@router.delete("/{run_id}", response_model=DeletionResult, responses=NOT_FOUND_409)
def delete_training_endpoint(run_id: str, db: DatabaseDep, files: FileStoreDep) -> DeletionResult:
    """Deletes one run with its adapter file, config and checkpoints."""
    return delete_training(db, files, run_id)
