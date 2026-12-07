"""Job manager races, driven directly with a controllable provider."""

import asyncio
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.db.database import Database
from app.db.repositories import get_job, insert_generation, save_job
from app.domain.jobs import AssetKind, Generation, GenerationParameters, Job, JobStatus
from app.services.inference.base import (
    CancelCheck,
    Cancelled,
    EditRequest,
    EditResult,
    ProgressReporter,
)
from app.services.jobs.manager import JobManager
from app.services.jobs.work import GenerationWork
from app.services.storage.files import FileStore
from tests.images import image_bytes


class GatedProvider:
    """Waits on `gate` before finishing; honors cancellation at its checkpoints."""

    id = "gated"
    name = "Motor de prueba"
    simulated = True

    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.gate = asyncio.Event()

    async def release(self) -> None:
        """Nothing to free: the gated provider keeps no state."""

    async def edit(
        self, request: EditRequest, progress: ProgressReporter, is_cancelled: CancelCheck
    ) -> EditResult:
        self.started.set()
        await progress.step(1, 1)
        await self.gate.wait()
        if is_cancelled():
            raise Cancelled
        return EditResult(image_png=image_bytes("PNG"), width=320, height=200)


async def make_manager(tmp_path: Path) -> tuple[JobManager, Database, FileStore]:
    db = Database(tmp_path / "jobs.db")
    db.migrate()
    files = FileStore(tmp_path / "storage", db)
    manager = JobManager(db, files)
    await manager.start()
    return manager, db, files


def new_job(db: Database, files: FileStore, job_id: str) -> tuple[Job, Generation]:
    data = image_bytes("PNG")
    source = files.save(
        data, kind=AssetKind.INPUT, extension="png", width=320, height=200, filename="a.png"
    )
    job = Job(id=job_id, status=JobStatus.QUEUED, created_at=datetime.now(UTC))
    generation = Generation(
        id=f"g-{job_id}",
        job_id=job_id,
        input_asset_id=source.id,
        input_thumbnail_id=source.id,
        prompt="test",
        model_preference="auto",
        parameters=GenerationParameters(seed=1, steps=1, guidance=3.5),
        created_at=datetime.now(UTC),
    )
    save_job(db, job)
    insert_generation(db, generation)
    return job, generation


@pytest.mark.anyio
async def test_cancel_right_after_pickup_is_not_overwritten(tmp_path: Path) -> None:
    manager, db, files = await make_manager(tmp_path)
    provider = GatedProvider()
    job, generation = new_job(db, files, "j1")

    await manager.submit(job, GenerationWork(db, files, generation, provider))
    await provider.started.wait()  # picked up; status may still read queued/preparing
    await manager.cancel("j1")
    provider.gate.set()
    for _ in range(100):
        stored = get_job(db, "j1")
        if stored and stored.status.is_terminal:
            break
        await asyncio.sleep(0.01)
    await manager.stop()

    assert stored is not None and stored.status is JobStatus.CANCELLED


@pytest.mark.anyio
async def test_cancel_while_queued_skips_the_job(tmp_path: Path) -> None:
    manager, db, files = await make_manager(tmp_path)
    blocker = GatedProvider()
    first, first_gen = new_job(db, files, "first")
    second, second_gen = new_job(db, files, "second")
    never = GatedProvider()

    await manager.submit(first, GenerationWork(db, files, first_gen, blocker))
    await blocker.started.wait()
    await manager.submit(second, GenerationWork(db, files, second_gen, never))
    await manager.cancel("second")
    blocker.gate.set()
    await asyncio.sleep(0.05)
    await manager.stop()

    stored = get_job(db, "second")
    assert stored is not None and stored.status is JobStatus.CANCELLED
    assert not never.started.is_set()


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
