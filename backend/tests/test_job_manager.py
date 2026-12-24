"""Job manager races, driven directly with a controllable provider."""

import asyncio
import threading
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.core.errors import AppError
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


class RecordingGuard:
    """Sleep guard double: records whether the manager is holding it."""

    def __init__(self) -> None:
        self.held = False
        self.events: list[str] = []

    def hold(self) -> None:
        self.held = True
        self.events.append("hold")

    def release(self) -> None:
        self.held = False
        self.events.append("release")


async def make_manager(
    tmp_path: Path, sleep_guard: RecordingGuard | None = None, sleep_release_grace: float = 0
) -> tuple[JobManager, Database, FileStore]:
    db = Database(tmp_path / "jobs.db")
    db.migrate()
    files = FileStore(tmp_path / "storage", db)
    manager = JobManager(db, files, sleep_guard, sleep_release_grace=sleep_release_grace)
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


async def wait_terminal(db: Database, job_id: str) -> Job:
    for _ in range(200):
        stored = get_job(db, job_id)
        if stored and stored.status.is_terminal:
            return stored
        await asyncio.sleep(0.01)
    raise AssertionError(f"job {job_id} did not finish")


@pytest.mark.anyio
async def test_sleep_guard_is_held_while_jobs_are_live(tmp_path: Path) -> None:
    guard = RecordingGuard()
    manager, db, files = await make_manager(tmp_path, guard)
    first, second = GatedProvider(), GatedProvider()
    job1, gen1 = new_job(db, files, "j1")
    job2, gen2 = new_job(db, files, "j2")

    assert not guard.held
    await manager.submit(job1, GenerationWork(db, files, gen1, first))
    await manager.submit(job2, GenerationWork(db, files, gen2, second))
    await first.started.wait()
    assert guard.held

    first.gate.set()
    await wait_terminal(db, "j1")
    await second.started.wait()
    assert guard.held  # the queue still has work: no release between jobs

    second.gate.set()
    await wait_terminal(db, "j2")
    await asyncio.sleep(0.01)
    await manager.stop()

    assert not guard.held
    # Held from the first submit until the queue emptied: no release in between.
    first_release = guard.events.index("release")
    assert set(guard.events[:first_release]) == {"hold"}


@pytest.mark.anyio
async def test_sleep_guard_is_released_when_the_last_job_is_cancelled(tmp_path: Path) -> None:
    guard = RecordingGuard()
    manager, db, files = await make_manager(tmp_path, guard)
    provider = GatedProvider()
    job, generation = new_job(db, files, "j1")

    await manager.submit(job, GenerationWork(db, files, generation, provider))
    await provider.started.wait()
    await manager.cancel("j1")
    provider.gate.set()
    await wait_terminal(db, "j1")
    await asyncio.sleep(0.01)

    assert not guard.held
    await manager.stop()


@pytest.mark.anyio
async def test_stop_releases_the_sleep_guard(tmp_path: Path) -> None:
    guard = RecordingGuard()
    manager, db, files = await make_manager(tmp_path, guard)
    provider = GatedProvider()
    job, generation = new_job(db, files, "j1")

    await manager.submit(job, GenerationWork(db, files, generation, provider))
    await provider.started.wait()
    await manager.stop()  # shutdown with a job still running

    assert not guard.held


@pytest.mark.anyio
async def test_sleep_guard_bridges_jobs_submitted_one_after_another(tmp_path: Path) -> None:
    """B-25: a sequential client empties the queue for a moment between jobs; the guard must
    not be released in that gap, only once the grace period passes with no new job."""
    guard = RecordingGuard()
    manager, db, files = await make_manager(tmp_path, guard, sleep_release_grace=0.2)
    first, second = GatedProvider(), GatedProvider()
    job1, gen1 = new_job(db, files, "j1")
    job2, gen2 = new_job(db, files, "j2")

    await manager.submit(job1, GenerationWork(db, files, gen1, first))
    first.gate.set()
    await wait_terminal(db, "j1")
    await asyncio.sleep(0.05)  # the queue is empty, still inside the grace period
    assert guard.held

    await manager.submit(job2, GenerationWork(db, files, gen2, second))
    second.gate.set()
    await wait_terminal(db, "j2")
    assert "release" not in guard.events  # the first grace timer was cancelled

    await asyncio.sleep(0.3)  # the grace period passes with nothing queued
    assert not guard.held
    assert guard.events.count("release") == 1
    await manager.stop()


@pytest.mark.anyio
async def test_stop_releases_the_sleep_guard_during_the_grace_period(tmp_path: Path) -> None:
    guard = RecordingGuard()
    manager, db, files = await make_manager(tmp_path, guard, sleep_release_grace=60)
    provider = GatedProvider()
    job, generation = new_job(db, files, "j1")

    await manager.submit(job, GenerationWork(db, files, generation, provider))
    provider.gate.set()
    await wait_terminal(db, "j1")
    await asyncio.sleep(0.01)
    assert guard.held  # grace period running

    await manager.stop()
    assert not guard.held


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_a_job_does_not_read_as_finished_before_it_is_stored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """B-18: deleting from the history checks SQLite, so a client told "completed" while the
    final write was still pending got a 409 for a job that had finished."""
    saving, resume = threading.Event(), threading.Event()

    def slow_final_save(db: Database, job: Job) -> None:
        if job.status.is_terminal:
            saving.set()
            assert resume.wait(5)
        save_job(db, job)

    monkeypatch.setattr("app.services.jobs.manager.save_job", slow_final_save)
    manager, db, files = await make_manager(tmp_path)
    provider = GatedProvider()
    provider.gate.set()
    job, generation = new_job(db, files, "j1")
    updates = manager.subscribe("j1")

    await manager.submit(job, GenerationWork(db, files, generation, provider))
    try:
        assert await asyncio.to_thread(saving.wait, 5)
        live = await manager.get("j1")
        assert live is not None and not live.status.is_terminal
        # Too late to cancel, even though it does not read as finished yet.
        with pytest.raises(AppError) as error:
            await manager.cancel("j1")
        assert error.value.status_code == 409
    finally:
        resume.set()

    async with asyncio.timeout(5):
        while not (update := await updates.get()).status.is_terminal:
            pass
    assert update.status is JobStatus.COMPLETED
    stored = get_job(db, "j1")
    assert stored is not None and stored.status is JobStatus.COMPLETED
    await manager.stop()
