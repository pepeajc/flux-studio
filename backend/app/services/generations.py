"""Creating and reading generations (an edit request plus its job and assets)."""

import asyncio
import uuid
from dataclasses import dataclass

from app.core.config import Settings
from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.db.database import Database
from app.db.repositories import (
    generation_in_batch,
    get_assets,
    get_generation,
    get_job,
    insert_generation,
    list_generations,
    save_job,
    utc_now,
)
from app.domain.jobs import (
    TERMINAL_STATUSES,
    Asset,
    AssetKind,
    Generation,
    GenerationEffect,
    GenerationParameters,
    Job,
    JobStatus,
)
from app.schemas.jobs import (
    MAX_PROMPT_LENGTH,
    GenerationLora,
    GenerationParametersSchema,
    GenerationResponse,
    HistoryPage,
)
from app.services.effects.gradient_map import find_palette
from app.services.inference.base import EditProvider, LoraSpec
from app.services.inference.registry import ProviderRegistry
from app.services.jobs.manager import JobManager
from app.services.jobs.work import GenerationWork
from app.services.loras import resolve_lora
from app.services.storage.files import FileStore, safe_stem
from app.services.storage.images import inspect_image, make_thumbnail


@dataclass(frozen=True, slots=True)
class NewGeneration:
    image: bytes
    filename: str | None
    prompt: str
    model_preference: str
    parameters: GenerationParametersSchema
    lora: GenerationLora | None = None
    angle: str | None = None
    max_input_side: int | None = None
    effect: GenerationEffect | None = None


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
    max_input_side = request.max_input_side
    if max_input_side is not None and not (
        settings.min_image_side <= max_input_side <= settings.max_working_side
    ):
        raise InvalidInputError(
            f"El tamaño de trabajo debe estar entre {settings.min_image_side} y "
            f"{settings.max_working_side} px."
        )
    palette_id = request.effect.palette if request.effect else None
    if palette_id is not None and find_palette(palette_id) is None:
        raise NotFoundError(f"No existe ninguna paleta con el identificador «{palette_id}».")
    # Resolve before storing anything, so a missing engine leaves no orphan files.
    provider, lora = await _resolve_engine(request, db=db, files=files, providers=providers)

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
        lora_adapter_id=request.lora.adapter_id if request.lora else None,
        lora_scale=request.lora.scale if request.lora else None,
        angle=request.angle,
        effect=request.effect,
    )
    await asyncio.to_thread(save_job, db, job)
    await asyncio.to_thread(insert_generation, db, generation)
    assets = await asyncio.to_thread(get_assets, db, [input_id, thumb_id])
    # Snapshot before submitting: from then on the worker mutates `job` and `generation`.
    response = GenerationResponse.from_domain(generation, job, assets)
    await manager.submit(
        job,
        GenerationWork(db, files, generation, provider, lora, max_input_side=max_input_side),
    )
    return response


async def _resolve_engine(
    request: NewGeneration, *, db: Database, files: FileStore, providers: ProviderRegistry
) -> tuple[EditProvider, LoraSpec | None]:
    """Without a LoRA, the preference decides (Auto policy). With one, the adapter's base does
    (ADR 0011); an explicit preference it contradicts is refused, never swapped. The angle
    engine (ADR 0013) is only reached explicitly, with an angle and without an adapter."""
    if request.model_preference == "angles":
        if request.lora is not None:
            raise ConflictError("El motor de ángulos no admite adaptadores LoRA.")
        if request.angle is None:
            raise InvalidInputError("Elige un ángulo de cámara.")
        return providers.resolve_angles(), None
    if request.model_preference == "cloud" and request.lora is not None:
        raise ConflictError("El motor en la nube no admite adaptadores LoRA.")
    if request.angle is not None:
        raise InvalidInputError("El ángulo de cámara solo se usa con el motor de ángulos.")
    if request.lora is None:
        return providers.resolve(request.model_preference), None
    return await asyncio.to_thread(
        resolve_lora, db, files, providers, request.lora, request.model_preference
    )


def _asset_ids(generation: Generation) -> list[str]:
    ids = [
        generation.input_asset_id,
        generation.input_thumbnail_id,
        generation.output_asset_id,
        generation.output_thumbnail_id,
    ]
    return [i for i in ids if i]


def _delete_rows(
    db: Database, generation_ids: list[str], job_ids: list[str], asset_ids: list[str]
) -> None:
    """One transaction: generations first (they reference jobs and assets), then the rest."""
    if not generation_ids:
        return
    with db.connect() as c:
        placeholders = ",".join("?" for _ in generation_ids)
        c.execute(f"DELETE FROM generations WHERE id IN ({placeholders})", generation_ids)
        if asset_ids:
            placeholders = ",".join("?" for _ in asset_ids)
            c.execute(f"DELETE FROM assets WHERE id IN ({placeholders})", asset_ids)
        if job_ids:
            placeholders = ",".join("?" for _ in job_ids)
            c.execute(f"DELETE FROM jobs WHERE id IN ({placeholders})", job_ids)


def _remove_files(files: FileStore, assets: list[Asset]) -> None:
    for asset in assets:
        files.delete(asset)


def delete_generation(db: Database, files: FileStore, generation_id: str) -> int:
    """Deletes one generation with its job and asset files. Sync. 409 while the job runs."""
    generation = get_generation(db, generation_id)
    if generation is None:
        raise NotFoundError("Esa edición no existe.")
    job = get_job(db, generation.job_id)
    if job is not None and not job.status.is_terminal:
        raise ConflictError("Esta edición está en marcha; cancérala o espera a que termine.")
    if generation_in_batch(db, generation.id):
        # It shares its images with a batch image (B-40): deleting them here would break it.
        raise ConflictError("Esta edición es parte de un lote; se borra al borrar el lote.")
    asset_ids = _asset_ids(generation)
    assets = list(get_assets(db, asset_ids).values())
    _delete_rows(db, [generation.id], [generation.job_id], asset_ids)
    _remove_files(files, assets)
    return 1


def clear_history(db: Database, files: FileStore) -> int:
    """Deletes every finished generation (completed, failed or cancelled) with their files.

    Refuses while anything is queued or running: the worker would keep writing into assets
    we just deleted. Edits of a batch (B-40) stay: they go with their batch.
    """
    terminal = tuple(s.value for s in TERMINAL_STATUSES)
    with db.connect() as c:
        placeholders = ",".join("?" for _ in terminal)
        running: int = c.execute(
            f"""SELECT COUNT(*) FROM generations g JOIN jobs j ON j.id = g.job_id
                WHERE j.status NOT IN ({placeholders})""",
            terminal,
        ).fetchone()[0]
    if running:
        raise ConflictError("Hay ediciones en marcha; cancéralas o espera antes de borrar todo.")
    with db.connect() as c:
        rows = c.execute(
            """SELECT g.id, g.job_id, g.input_asset_id, g.input_thumbnail_id,
                      g.output_asset_id, g.output_thumbnail_id
               FROM generations g
               WHERE g.id NOT IN (SELECT generation_id FROM batch_items
                                  WHERE generation_id IS NOT NULL)"""
        ).fetchall()
        generation_ids = [row["id"] for row in rows]
        job_ids = [row["job_id"] for row in rows]
        asset_ids = [
            row[key]
            for row in rows
            for key in (
                "input_asset_id",
                "input_thumbnail_id",
                "output_asset_id",
                "output_thumbnail_id",
            )
            if row[key]
        ]
    assets = list(get_assets(db, asset_ids).values())
    _delete_rows(db, generation_ids, job_ids, asset_ids)
    _remove_files(files, assets)
    return len(generation_ids)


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
