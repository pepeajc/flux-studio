from fastapi import APIRouter, status

from app.api.deps import DatabaseDep, FileStoreDep
from app.schemas.jobs import error_responses
from app.schemas.maintenance import CleanupResult, StorageUsage
from app.services.maintenance import cleanup_storage, read_storage_usage

router = APIRouter(prefix="/maintenance", tags=["maintenance"])


# Sync endpoints: SQLite reads and the disk walk run in FastAPI's threadpool.
@router.get("/storage", response_model=StorageUsage)
def storage_usage(db: DatabaseDep, files: FileStoreDep) -> StorageUsage:
    """Disk usage of the storage directory, with its unreferenced content."""
    usage = read_storage_usage(db, files)
    return StorageUsage(
        total_bytes=usage.total_bytes,
        orphan_files=len(usage.orphan_files),
        orphan_bytes=sum(f.size for f in usage.orphan_files),
        unreferenced_assets=len(usage.unreferenced_assets),
        unreferenced_bytes=sum(a.size for a in usage.unreferenced_assets),
    )


@router.post(
    "/cleanup",
    response_model=CleanupResult,
    responses=error_responses({status.HTTP_409_CONFLICT: "A job is queued or running"}),
)
def cleanup(db: DatabaseDep, files: FileStoreDep) -> CleanupResult:
    """Deletes orphan files (no asset row) and unreferenced assets (row + file)."""
    deleted_files, deleted_assets, freed = cleanup_storage(db, files)
    return CleanupResult(
        deleted_files=deleted_files, deleted_assets=deleted_assets, freed_bytes=freed
    )
