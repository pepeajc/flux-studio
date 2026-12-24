"""Local job queue: one heavy job at a time (plan §3), progress fan-out for SSE.

Live state of running jobs is kept in memory and published on every change; SQLite is written on
status transitions only (not on every step), so progress never waits on disk. What a job does is
a `JobWork` (app.services.jobs.work): generations run an engine, training runs mflux-train in a
subprocess — both share this single queue and worker.
"""

import asyncio
import contextlib
import dataclasses
import logging
from dataclasses import dataclass

from app.core.errors import AppError, NotFoundError
from app.db.database import Database
from app.db.repositories import get_job, mark_interrupted_jobs, save_job, utc_now
from app.domain.jobs import ErrorKind, Job, JobError, JobStatus
from app.services.inference.base import Cancelled, ProviderError
from app.services.jobs.work import JobWork
from app.services.storage.files import FileStore
from app.services.system.sleep_guard import NullSleepGuard, SleepGuard

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class _Pending:
    job: Job
    work: JobWork


class _Reporter:
    """The manager's progress bridge: persists transitions, publishes step updates."""

    def __init__(self, manager: "JobManager", job: Job) -> None:
        self.manager = manager
        self.job = job

    async def preparing(self) -> None:
        await self.manager._transition(self.job, JobStatus.PREPARING)

    async def loading_model(self) -> None:
        await self.manager._transition(self.job, JobStatus.LOADING_MODEL)

    async def running(self) -> None:
        """No per-step progress (cloud): RUNNING with `step`/`total_steps` left empty."""
        first = self.job.status is not JobStatus.RUNNING
        self.job.status = JobStatus.RUNNING
        if first:
            await asyncio.to_thread(save_job, self.manager.db, self.job)
        self.manager._publish(self.job)

    async def saving(self) -> None:
        await self.manager._transition(self.job, JobStatus.SAVING)

    async def step(self, step: int, total_steps: int) -> None:
        first = self.job.status is not JobStatus.RUNNING
        self.job.status = JobStatus.RUNNING
        self.job.step = step
        self.job.total_steps = total_steps
        if first:
            await asyncio.to_thread(save_job, self.manager.db, self.job)
        self.manager._publish(self.job)


# How long the sleep guard outlives an empty queue (B-25). A client that submits jobs one after
# another leaves a gap of a few hundred ms between them; if macOS's idle timer has already
# expired, it sleeps in that gap and a new assertion does not wake it.
SLEEP_RELEASE_GRACE_SECONDS = 120.0


class JobManager:
    def __init__(
        self,
        db: Database,
        files: FileStore,
        sleep_guard: SleepGuard | None = None,
        sleep_release_grace: float = SLEEP_RELEASE_GRACE_SECONDS,
    ) -> None:
        self.db = db
        self.files = files
        # Held while any job is live (queued or running) so the Mac does not sleep (B-22), and
        # for a grace period after the queue empties (B-25).
        self._sleep_guard: SleepGuard = sleep_guard or NullSleepGuard()
        self._sleep_release_grace = sleep_release_grace
        self._sleep_release: asyncio.TimerHandle | None = None
        self._queue: asyncio.Queue[str] = asyncio.Queue()
        self._pending: dict[str, _Pending] = {}
        self._live: dict[str, Job] = {}
        self._cancel_requested: set[str] = set()
        # Outcome decided, final write in progress (B-18): too late to cancel.
        self._finishing: set[str] = set()
        self._subscribers: dict[str, set[asyncio.Queue[Job]]] = {}
        self._worker: asyncio.Task[None] | None = None

    # ------------------------------------------------------------ lifecycle

    async def start(self) -> int:
        """Applies the restart policy and starts the worker. Returns interrupted jobs."""
        interrupted = await asyncio.to_thread(mark_interrupted_jobs, self.db)
        if interrupted:
            logger.warning("Marked %d unfinished job(s) as interrupted", interrupted)
        self._worker = asyncio.create_task(self._run(), name="job-worker")
        return interrupted

    async def stop(self) -> None:
        if self._worker:
            self._worker.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._worker
            self._worker = None
        self._cancel_sleep_release()
        self._sleep_guard.release()

    # -------------------------------------------------------------- public

    async def submit(self, job: Job, work: JobWork) -> None:
        self._live[job.id] = job
        self._cancel_sleep_release()
        self._sleep_guard.hold()
        self._pending[job.id] = _Pending(job, work)
        await self._queue.put(job.id)

    async def get(self, job_id: str) -> Job | None:
        live = self._live.get(job_id)
        if live:
            return dataclasses.replace(live)
        return await asyncio.to_thread(get_job, self.db, job_id)

    async def cancel(self, job_id: str) -> Job:
        job = self._live.get(job_id)
        if job is None:
            stored = await asyncio.to_thread(get_job, self.db, job_id)
            if stored is None:
                raise NotFoundError("Ese trabajo no existe.")
            raise AppError(ErrorKind.CONFLICT, "El trabajo ya ha terminado.", status_code=409)
        if job_id in self._finishing:
            raise AppError(ErrorKind.CONFLICT, "El trabajo ya ha terminado.", status_code=409)

        # The worker takes a job out of `_pending` synchronously when it picks it up, so this is
        # the reliable "has it started?" check; `job.status` may still read QUEUED for a moment
        # after pickup.
        if self._pending.pop(job_id, None) is not None:
            await self._finish(job, JobStatus.CANCELLED)  # never started; the worker skips it
        else:
            self._cancel_requested.add(job_id)  # running; stops at the next checkpoint
        return dataclasses.replace(job)

    def subscribe(self, job_id: str) -> asyncio.Queue[Job]:
        queue: asyncio.Queue[Job] = asyncio.Queue()
        self._subscribers.setdefault(job_id, set()).add(queue)
        return queue

    def unsubscribe(self, job_id: str, queue: asyncio.Queue[Job]) -> None:
        subscribers = self._subscribers.get(job_id)
        if subscribers is not None:
            subscribers.discard(queue)
            if not subscribers:
                del self._subscribers[job_id]

    # ------------------------------------------------------------ internals

    def _publish(self, job: Job) -> None:
        snapshot = dataclasses.replace(job)
        for queue in self._subscribers.get(job.id, ()):
            queue.put_nowait(snapshot)

    async def _transition(self, job: Job, status: JobStatus) -> None:
        job.status = status
        await asyncio.to_thread(save_job, self.db, job)
        self._publish(job)

    async def _finish(self, job: Job, status: JobStatus, error: JobError | None = None) -> None:
        # Stored first, visible after: whoever reads a finished job (polling or SSE) must find it
        # finished in SQLite too, which is what deleting from the history checks (B-18).
        finished = dataclasses.replace(job, status=status, error=error, finished_at=utc_now())
        self._finishing.add(job.id)
        try:
            await asyncio.to_thread(save_job, self.db, finished)
        finally:
            self._finishing.discard(job.id)
        job.status, job.error, job.finished_at = status, error, finished.finished_at
        self._publish(job)
        self._live.pop(job.id, None)
        self._cancel_requested.discard(job.id)
        if not self._live:
            self._schedule_sleep_release()

    def _schedule_sleep_release(self) -> None:
        self._cancel_sleep_release()
        if self._sleep_release_grace <= 0:
            self._sleep_guard.release()
            return
        loop = asyncio.get_running_loop()
        self._sleep_release = loop.call_later(self._sleep_release_grace, self._release_if_idle)

    def _cancel_sleep_release(self) -> None:
        if self._sleep_release is not None:
            self._sleep_release.cancel()
            self._sleep_release = None

    def _release_if_idle(self) -> None:
        self._sleep_release = None
        if not self._live:
            self._sleep_guard.release()

    async def _run(self) -> None:
        while True:
            job_id = await self._queue.get()
            pending = self._pending.pop(job_id, None)
            if pending is None:  # cancelled while queued
                continue
            try:
                await self._process(pending)
            except Exception:  # never let one job kill the worker
                logger.exception("Job %s crashed outside the normal error paths", job_id)

    async def _process(self, pending: _Pending) -> None:
        job, work = pending.job, pending.work

        def is_cancelled() -> bool:
            return job.id in self._cancel_requested

        reporter = _Reporter(self, job)
        try:
            job.started_at = utc_now()
            await work.run(reporter, is_cancelled, job)
            await self._finish(job, JobStatus.COMPLETED)
        except Cancelled:
            await self._finish(job, JobStatus.CANCELLED)
        except ProviderError as error:
            await self._finish(job, JobStatus.FAILED, JobError(error.kind, error.message))
        except Exception:
            logger.exception("Job %s failed unexpectedly", job.id)
            await self._finish(
                job, JobStatus.FAILED, JobError(ErrorKind.INFERENCE, work.failure_message)
            )
