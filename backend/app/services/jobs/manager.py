"""Local job queue: one heavy job at a time (plan §3), progress fan-out for SSE.

Live state of running jobs is kept in memory and published on every change; SQLite is written on
status transitions only (not on every step), so progress never waits on disk.
"""

import asyncio
import contextlib
import dataclasses
import logging
import secrets
from dataclasses import dataclass

from app.core.errors import AppError, NotFoundError
from app.db.database import Database
from app.db.repositories import (
    get_asset,
    get_job,
    mark_interrupted_jobs,
    save_generation_outcome,
    save_job,
    utc_now,
)
from app.domain.jobs import (
    AssetKind,
    ErrorKind,
    Generation,
    Job,
    JobError,
    JobStatus,
)
from app.services.inference.base import (
    Cancelled,
    EditProvider,
    EditRequest,
    ProviderError,
)
from app.services.storage.files import FileStore, safe_stem
from app.services.storage.images import make_thumbnail

logger = logging.getLogger(__name__)

MAX_SEED = 2**32 - 1
UNEXPECTED_ERROR = "La edición falló por un error inesperado."


@dataclass(slots=True)
class _Pending:
    job: Job
    generation: Generation
    provider: EditProvider


class _Reporter:
    def __init__(self, manager: "JobManager", job: Job) -> None:
        self.manager = manager
        self.job = job

    async def loading_model(self) -> None:
        await self.manager._transition(self.job, JobStatus.LOADING_MODEL)

    async def step(self, step: int, total_steps: int) -> None:
        first = self.job.status is not JobStatus.RUNNING
        self.job.status = JobStatus.RUNNING
        self.job.step = step
        self.job.total_steps = total_steps
        if first:
            await asyncio.to_thread(save_job, self.manager.db, self.job)
        self.manager._publish(self.job)


class JobManager:
    def __init__(self, db: Database, files: FileStore) -> None:
        self.db = db
        self.files = files
        self._queue: asyncio.Queue[str] = asyncio.Queue()
        self._pending: dict[str, _Pending] = {}
        self._live: dict[str, Job] = {}
        self._cancel_requested: set[str] = set()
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

    # -------------------------------------------------------------- public

    async def submit(self, job: Job, generation: Generation, provider: EditProvider) -> None:
        self._live[job.id] = job
        self._pending[job.id] = _Pending(job, generation, provider)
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
        if job.status.is_terminal:
            # Finished but not yet dropped from memory (it is being persisted right now).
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
        job.status = status
        job.error = error
        job.finished_at = utc_now()
        await asyncio.to_thread(save_job, self.db, job)
        self._publish(job)
        self._live.pop(job.id, None)
        self._cancel_requested.discard(job.id)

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
        job, generation, provider = pending.job, pending.generation, pending.provider

        def is_cancelled() -> bool:
            return job.id in self._cancel_requested

        try:
            job.started_at = utc_now()
            # Record the engine up front so a failed edit still says which engine failed.
            generation.engine_id = provider.id
            generation.engine_name = provider.name
            generation.simulated = provider.simulated
            await asyncio.to_thread(save_generation_outcome, self.db, generation)
            await self._transition(job, JobStatus.PREPARING)
            input_asset = await asyncio.to_thread(get_asset, self.db, generation.input_asset_id)
            if input_asset is None:
                raise ProviderError(ErrorKind.INVALID_INPUT, "No se encontró la imagen de entrada.")
            image = await asyncio.to_thread(self.files.resolve(input_asset).read_bytes)
            if is_cancelled():
                raise Cancelled

            seed = generation.parameters.seed
            if seed is None:
                seed = secrets.randbelow(MAX_SEED + 1)
            request = EditRequest(
                image=image, prompt=generation.prompt, parameters=generation.parameters, seed=seed
            )
            started = asyncio.get_running_loop().time()
            result = await provider.edit(request, _Reporter(self, job), is_cancelled)
            duration_ms = round((asyncio.get_running_loop().time() - started) * 1000)

            await self._transition(job, JobStatus.SAVING)
            stem = safe_stem(input_asset.filename)
            output = await asyncio.to_thread(
                self.files.save,
                result.image_png,
                kind=AssetKind.OUTPUT,
                extension="png",
                width=result.width,
                height=result.height,
                filename=f"{stem}-editada.png",
            )
            thumb_bytes, tw, th = await asyncio.to_thread(make_thumbnail, result.image_png)
            thumb = await asyncio.to_thread(
                self.files.save,
                thumb_bytes,
                kind=AssetKind.THUMBNAIL,
                extension="webp",
                width=tw,
                height=th,
                filename=f"{stem}-editada-miniatura.webp",
            )

            generation.output_asset_id = output.id
            generation.output_thumbnail_id = thumb.id
            generation.seed_used = seed
            generation.duration_ms = duration_ms
            await asyncio.to_thread(save_generation_outcome, self.db, generation)
            await self._finish(job, JobStatus.COMPLETED)

        except Cancelled:
            await self._finish(job, JobStatus.CANCELLED)
        except ProviderError as error:
            await self._finish(job, JobStatus.FAILED, JobError(error.kind, error.message))
        except Exception:
            logger.exception("Job %s failed unexpectedly", job.id)
            await self._finish(
                job, JobStatus.FAILED, JobError(ErrorKind.INFERENCE, UNEXPECTED_ERROR)
            )
