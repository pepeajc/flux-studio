import asyncio
from collections.abc import AsyncIterable

from fastapi import APIRouter, status
from fastapi.sse import EventSourceResponse, ServerSentEvent

from app.api.deps import JobManagerDep
from app.core.errors import NotFoundError
from app.schemas.jobs import JobResponse, error_responses

router = APIRouter(prefix="/jobs", tags=["jobs"])

KEEPALIVE_SECONDS = 15
NOT_FOUND = error_responses({status.HTTP_404_NOT_FOUND: "Job not found"})


@router.get("/{job_id}", response_model=JobResponse, responses=NOT_FOUND)
async def get_job(job_id: str, manager: JobManagerDep) -> JobResponse:
    job = await manager.get(job_id)
    if job is None:
        raise NotFoundError("Ese trabajo no existe.")
    return JobResponse.from_domain(job)


@router.get("/{job_id}/events", response_class=EventSourceResponse, responses=NOT_FOUND)
async def job_events(job_id: str, manager: JobManagerDep) -> AsyncIterable[ServerSentEvent]:
    """Job state as SSE `job` events: the current state first, then every change, closing
    after a terminal state (completed, failed, cancelled)."""
    # Subscribe before reading the current state so no update can slip in between.
    queue = manager.subscribe(job_id)
    try:
        job = await manager.get(job_id)
        if job is None:
            raise NotFoundError("Ese trabajo no existe.")
        yield ServerSentEvent(data=JobResponse.from_domain(job), event="job")
        while not job.status.is_terminal:
            try:
                job = await asyncio.wait_for(queue.get(), timeout=KEEPALIVE_SECONDS)
            except TimeoutError:
                yield ServerSentEvent(comment="keep-alive")
                continue
            yield ServerSentEvent(data=JobResponse.from_domain(job), event="job")
    finally:
        manager.unsubscribe(job_id, queue)


@router.post(
    "/{job_id}/cancel",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=JobResponse,
    responses=error_responses(
        {status.HTTP_404_NOT_FOUND: "Job not found", status.HTTP_409_CONFLICT: "Already finished"}
    ),
)
async def cancel_job(job_id: str, manager: JobManagerDep) -> JobResponse:
    """Requests cancellation. A queued job is cancelled at once; a running one stops at the
    engine's next checkpoint and reports `cancelled` through the events stream."""
    return JobResponse.from_domain(await manager.cancel(job_id))
