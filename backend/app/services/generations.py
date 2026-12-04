"""Creating and reading generations (an edit request plus its job and assets)."""

import asyncio
import uuid
from dataclasses import dataclass

from app.core.config import Settings
from app.core.errors import InvalidInputError, NotFoundError
from app.db.database import Database
from app.db.repositories import (
    get_assets,
    get_generation,
    get_job,
    insert_generation,
    list_generations,
    save_job,
    utc_now,
)
from app.domain.jobs import AssetKind, Generation, GenerationParameters, Job, JobStatus
from app.schemas.jobs import (
    MAX_PROMPT_LENGTH,
    GenerationParametersSchema,
    GenerationResponse,
    HistoryPage,
)
from app.services.inference.registry import ProviderRegistry
from app.services.jobs.manager import JobManager
from app.services.storage.files import FileStore, safe_stem
from app.services.storage.images import inspect_image, make_thumbnail


@dataclass(frozen=True, slots=True)
class NewGeneration:
    image: bytes
    filename: str | None
    prompt: str
    model_preference: str
    parameters: GenerationParametersSchema


def validate_prompt(prompt: str) -> str:
    cleaned = prompt.strip()
    if not cleaned:
        raise InvalidInputError("Describe qué quieres cambiar.")
    if len(cleaned) > MAX_PROMPT_LENGTH:
        raise InvalidInputError(f"La instrucción no puede pasar de {MAX_PROMPT_LENGTH} caracteres.")
    return cleaned


def _store_input(
    files: FileStore, data: bytes, filename: str | None, settings: Settings
) -> tuple[str, str]:
    """Validates and stores the input image and its thumbnail. Sync (Pillow, disk, SQLite)."""
    info = inspect_image(data, min_side=settings.min_image_side, max_side=settings.max_image_side)
    stem = safe_stem(filename)
    original = files.save(
        data,
        kind=AssetKind.INPUT,
        extension=info.extension,
        width=info.width,
        height=info.height,
        filename=f"{stem}.{info.extension}",
    )
    thumb_bytes, tw, th = make_thumbnail(data)
    thumb = files.save(
        thumb_bytes,
        kind=AssetKind.THUMBNAIL,
        extension="webp",
        width=tw,
        height=th,
        filename=f"{stem}-miniatura.webp",
    )
    return original.id, thumb.id


async def create_generation(
    request: NewGeneration,
    *,
    settings: Settings,
    db: Database,
    files: FileStore,
    providers: ProviderRegistry,
    manager: JobManager,
) -> GenerationResponse:
    prompt = validate_prompt(request.prompt)
    if len(request.image) > settings.max_upload_bytes:
        limit_mb = settings.max_upload_bytes // 1024**2
        raise InvalidInputError(f"La imagen supera el máximo de {limit_mb} MB.", status_code=413)
    # Resolve before storing anything, so a missing engine leaves no orphan files.
    provider = providers.resolve(request.model_preference)

    input_id, thumb_id = await asyncio.to_thread(
        _store_input, files, request.image, request.filename, settings
    )

    now = utc_now()
    job = Job(id=uuid.uuid4().hex, status=JobStatus.QUEUED, created_at=now)
    p = request.parameters
    generation = Generation(
        id=uuid.uuid4().hex,
        job_id=job.id,
        input_asset_id=input_id,
        input_thumbnail_id=thumb_id,
        prompt=prompt,
        model_preference=request.model_preference,
        parameters=GenerationParameters(seed=p.seed, steps=p.steps, guidance=p.guidance),
        created_at=now,
    )
    await asyncio.to_thread(save_job, db, job)
    await asyncio.to_thread(insert_generation, db, generation)
    assets = await asyncio.to_thread(get_assets, db, [input_id, thumb_id])
    # Snapshot before submitting: from then on the worker mutates `job` and `generation`.
    response = GenerationResponse.from_domain(generation, job, assets)
    await manager.submit(job, generation, provider)
    return response


def _asset_ids(generation: Generation) -> list[str]:
    ids = [
        generation.input_asset_id,
        generation.input_thumbnail_id,
        generation.output_asset_id,
        generation.output_thumbnail_id,
    ]
    return [i for i in ids if i]


def read_generation(db: Database, generation_id: str) -> GenerationResponse:
    """Sync. Uses the stored job; live progress comes from the job endpoints."""
    generation = get_generation(db, generation_id)
    if generation is None:
        raise NotFoundError("Esa edición no existe.")
    job = get_job(db, generation.job_id)
    if job is None:
        raise NotFoundError("Esa edición no tiene trabajo asociado.")
    return GenerationResponse.from_domain(generation, job, get_assets(db, _asset_ids(generation)))


def read_history(db: Database, limit: int, offset: int) -> HistoryPage:
    """Sync. Newest first."""
    page = list_generations(db, limit=limit, offset=offset)
    ids = [asset_id for generation, _ in page.items for asset_id in _asset_ids(generation)]
    assets = get_assets(db, ids)
    return HistoryPage(
        items=[GenerationResponse.from_domain(g, j, assets) for g, j in page.items],
        total=page.total,
        limit=limit,
        offset=offset,
    )
