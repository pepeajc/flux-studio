"""Batches of images processed with a preset (B-40, ADR 0019).

Every image is one job in the single queue. With an angle it runs as a generation (the same path
as `POST /generations`, so it is also in the history); with only a colour effect it runs
`apply_effect` and stores the result as an asset. Statuses come from the jobs.
"""

import asyncio
import dataclasses
import io
import json
import uuid
from dataclasses import dataclass

from PIL import Image

from app.core.config import Settings
from app.core.errors import AppError, ConflictError, InvalidInputError, NotFoundError
from app.db.database import Database
from app.db.repositories import (
    get_asset,
    get_assets,
    get_batch,
    get_batch_item,
    get_jobs,
    get_preset,
    insert_batch,
    insert_generation,
    list_batch_items,
    list_batches,
    save_job,
    update_batch_item,
    utc_now,
)
from app.domain.batches import (
    Batch,
    BatchItem,
    BatchItemStatus,
    PresetSnapshot,
    Treatment,
    batch_status,
    effective_treatment,
    item_status,
    remaining_seconds,
)
from app.domain.jobs import (
    TERMINAL_STATUSES,
    AssetKind,
    ErrorKind,
    Generation,
    GenerationParameters,
    Job,
    JobKind,
    JobStatus,
)
from app.schemas.batches import (
    MAX_BATCH_IMAGES,
    MAX_EXTERNAL_REF,
    BatchItemResponse,
    BatchPage,
    BatchResponse,
    PresetSnapshotSchema,
    TreatmentSchema,
)
from app.services.effects.apply import apply_effect
from app.services.generations import _store_input
from app.services.inference.base import CancelCheck, Cancelled, EditProvider, ProviderError
from app.services.inference.qwen_angles import GUIDANCE as ANGLE_GUIDANCE
from app.services.inference.qwen_angles import STEPS as ANGLE_STEPS
from app.services.inference.registry import ProviderRegistry
from app.services.jobs.manager import JobManager
from app.services.jobs.work import GenerationWork, WorkProgress
from app.services.presets import validate_treatment
from app.services.storage.files import FileStore, safe_stem
from app.services.storage.images import inspect_image, make_thumbnail

UNEXPECTED_ITEM_ERROR = "La imagen del lote falló por un error inesperado."

# Readable instruction for the history: the angle engine ignores it (the angle is its prompt).
ANGLE_LABELS = {
    "left45": "45° a la izquierda",
    "right45": "45° a la derecha",
    "low30": "desde abajo (30°)",
    "high30": "desde arriba (30°)",
    "high60": "desde muy arriba (60°)",
    "left45low30": "45° a la izquierda, desde abajo",
    "right45low30": "45° a la derecha, desde abajo",
    "left45high30": "45° a la izquierda, desde arriba",
}


@dataclass(frozen=True, slots=True)
class BatchImage:
    data: bytes
    filename: str | None
    external_ref: str


# ------------------------------------------------------------------ work


class BatchItemWork:
    """One image of a batch: through the angle engine (as a generation) or only the effect."""

    failure_message = UNEXPECTED_ITEM_ERROR

    def __init__(
        self,
        db: Database,
        files: FileStore,
        item: BatchItem,
        treatment: Treatment,
        generation: Generation | None = None,
        provider: EditProvider | None = None,
    ) -> None:
        self._db = db
        self._files = files
        self._item = item
        self._treatment = treatment
        self._generation = generation
        self._provider = provider

    async def run(self, progress: WorkProgress, is_cancelled: CancelCheck, job: Job) -> None:
        if self._generation is not None and self._provider is not None:
            # The effect, if any, is part of the generation: GenerationWork applies it.
            await GenerationWork(self._db, self._files, self._generation, self._provider).run(
                progress, is_cancelled, job
            )
            self._item.output_asset_id = self._generation.output_asset_id
            self._item.output_thumbnail_id = self._generation.output_thumbnail_id
        else:
            await self._run_effect(progress, is_cancelled)
        self._item.updated_at = utc_now()
        await asyncio.to_thread(update_batch_item, self._db, self._item)

    async def _run_effect(self, progress: WorkProgress, is_cancelled: CancelCheck) -> None:
        effect = self._treatment.effect
        if effect is None:  # validated when the batch or the rerun was created
            raise ProviderError(ErrorKind.INVALID_INPUT, "Esta imagen no tiene nada que aplicar.")
        await progress.preparing()
        asset = await asyncio.to_thread(get_asset, self._db, self._item.input_asset_id)
        if asset is None:
            raise ProviderError(ErrorKind.INVALID_INPUT, "No se encontró la imagen de entrada.")
        data = await asyncio.to_thread(self._files.resolve(asset).read_bytes)
        if is_cancelled():
            raise Cancelled
        await progress.running()
        png = await asyncio.to_thread(apply_effect, data, effect)
        if is_cancelled():
            raise Cancelled
        await progress.saving()
        await asyncio.to_thread(self._save_output, asset.filename, png)

    def _save_output(self, filename: str, png: bytes) -> None:
        stem = safe_stem(filename)
        with Image.open(io.BytesIO(png)) as image:
            width, height = image.size
        output = self._files.save(
            png,
            kind=AssetKind.OUTPUT,
            extension="png",
            width=width,
            height=height,
            filename=f"{stem}-efecto.png",
        )
        thumb_bytes, tw, th = make_thumbnail(png)
        thumb = self._files.save(
            thumb_bytes,
            kind=AssetKind.THUMBNAIL,
            extension="webp",
            width=tw,
            height=th,
            filename=f"{stem}-efecto-miniatura.webp",
        )
        self._item.output_asset_id = output.id
        self._item.output_thumbnail_id = thumb.id


def _new_run(item: BatchItem, treatment: Treatment, job: Job) -> Generation | None:
    """The generation an angle run needs (input shared with the item), or None."""
    if treatment.angle is None:
        return None
    return Generation(
        id=uuid.uuid4().hex,
        job_id=job.id,
        input_asset_id=item.input_asset_id,
        input_thumbnail_id=item.input_thumbnail_id,
        prompt=f"Ángulo: {ANGLE_LABELS.get(treatment.angle, treatment.angle)}",
        model_preference="angles",
        parameters=GenerationParameters(seed=None, steps=ANGLE_STEPS, guidance=ANGLE_GUIDANCE),
        created_at=job.created_at,
        angle=treatment.angle,
        effect=treatment.effect,
    )


def _new_job(treatment: Treatment) -> Job:
    return Job(
        id=uuid.uuid4().hex,
        status=JobStatus.QUEUED,
        created_at=utc_now(),
        kind=JobKind.GENERATION if treatment.angle else JobKind.BATCH_ITEM,
    )


def _resolve_provider(providers: ProviderRegistry, treatment: Treatment) -> EditProvider | None:
    return providers.resolve_angles() if treatment.angle else None


# -------------------------------------------------------------- responses


def _item_response(item: BatchItem, job: Job) -> BatchItemResponse:
    stamps = [item.updated_at, *(t for t in (job.started_at, job.finished_at) if t)]
    return BatchItemResponse(
        id=item.id,
        position=item.position,
        external_ref=item.external_ref,
        status=item_status(job.status),
        step=job.step,
        total_steps=job.total_steps,
        error_kind=job.error.kind if job.error else None,
        error_message=job.error.message if job.error else None,
        input_asset_id=item.input_asset_id,
        input_thumbnail_id=item.input_thumbnail_id,
        output_asset_id=item.output_asset_id,
        output_thumbnail_id=item.output_thumbnail_id,
        generation_id=item.generation_id,
        override=TreatmentSchema.from_domain(item.override) if item.override else None,
        updated_at=max(stamps),
    )


def _batch_response(batch: Batch, items: list[BatchItem], jobs: dict[str, Job]) -> BatchResponse:
    pairs = [(item, jobs[item.job_id]) for item in items]
    statuses = [item_status(job.status) for _, job in pairs]
    status = batch_status(statuses)
    unfinished = [(i, j) for i, j in pairs if not j.status.is_terminal]
    finished_stamps = [j.finished_at for _, j in pairs if j.finished_at]
    return BatchResponse(
        id=batch.id,
        label=batch.label,
        source=batch.source,
        status=status,
        preset=PresetSnapshotSchema.from_snapshot(batch.preset),
        total=len(items),
        done=statuses.count(BatchItemStatus.COMPLETED),
        failed=statuses.count(BatchItemStatus.FAILED),
        estimated_seconds_remaining=sum(
            remaining_seconds(effective_treatment(batch, i), j) for i, j in unfinished
        )
        if unfinished
        else None,
        editor_path=BatchResponse.editor_path_for(batch),
        items=[_item_response(item, job) for item, job in pairs],
        created_at=batch.created_at,
        finished_at=max(finished_stamps) if not unfinished and finished_stamps else None,
    )


async def _live_jobs(manager: JobManager, jobs: dict[str, Job]) -> dict[str, Job]:
    """Stored jobs with the live progress of the unfinished ones (SQLite only has transitions)."""
    merged = dict(jobs)
    for job_id, job in jobs.items():
        if not job.status.is_terminal:
            live = await manager.get(job_id)
            if live is not None:
                merged[job_id] = live
    return merged


def _load(db: Database, batches: list[Batch]) -> tuple[dict[str, list[BatchItem]], dict[str, Job]]:
    items = list_batch_items(db, [b.id for b in batches])
    job_ids = [item.job_id for group in items.values() for item in group]
    return items, get_jobs(db, job_ids)


# ---------------------------------------------------------------- create


def parse_refs(raw: str, count: int) -> list[str]:
    try:
        refs = json.loads(raw)
    except json.JSONDecodeError as error:
        raise InvalidInputError("`refs` debe ser una lista JSON de referencias.") from error
    if not isinstance(refs, list) or not all(isinstance(r, str) for r in refs):
        raise InvalidInputError("`refs` debe ser una lista JSON de referencias.")
    if len(refs) != count:
        raise InvalidInputError(
            f"Hay {count} imágenes y {len(refs)} referencias: deben coincidir una a una."
        )
    for position, ref in enumerate(refs, start=1):
        if not 1 <= len(ref) <= MAX_EXTERNAL_REF:
            raise InvalidInputError(
                f"La referencia de la imagen {position} debe tener entre 1 y "
                f"{MAX_EXTERNAL_REF} caracteres."
            )
    return refs


def _check_images(images: list[BatchImage], settings: Settings) -> None:
    """Every image before storing any, so a bad one leaves no files behind. Sync (Pillow)."""
    for position, image in enumerate(images, start=1):
        name = image.filename or f"La imagen {position}"
        if len(image.data) > settings.max_upload_bytes:
            limit_mb = settings.max_upload_bytes // 1024**2
            raise InvalidInputError(
                f"{name}: pesa más de {limit_mb} MB, el máximo permitido.", status_code=413
            )
        try:
            inspect_image(
                image.data, min_side=settings.min_image_side, max_side=settings.max_image_side
            )
        except AppError as error:
            raise InvalidInputError(f"{name}: {error.message}", error.status_code) from error


async def create_batch(
    preset_id: str,
    images: list[BatchImage],
    label: str | None,
    source: str | None,
    *,
    settings: Settings,
    db: Database,
    files: FileStore,
    providers: ProviderRegistry,
    manager: JobManager,
) -> BatchResponse:
    if not images:
        raise InvalidInputError("Sube al menos una imagen.")
    if len(images) > MAX_BATCH_IMAGES:
        raise InvalidInputError(f"Un lote admite como mucho {MAX_BATCH_IMAGES} imágenes.")
    preset = await asyncio.to_thread(get_preset, db, preset_id)
    if preset is None:
        raise NotFoundError("Ese preset no existe.")
    treatment = preset.treatment
    # Before storing anything: a missing engine or a bad image leaves no orphan files.
    provider = _resolve_provider(providers, treatment)
    await asyncio.to_thread(_check_images, images, settings)

    now = utc_now()
    batch = Batch(
        id=uuid.uuid4().hex,
        label=(label or "").strip() or None,
        source=(source or "").strip() or None,
        preset=PresetSnapshot(preset_id=preset.id, name=preset.name, treatment=treatment),
        created_at=now,
    )
    items: list[BatchItem] = []
    jobs: dict[str, Job] = {}
    generations: dict[str, Generation] = {}
    for position, image in enumerate(images, start=1):
        input_id, thumb_id = await asyncio.to_thread(
            _store_input, files, image.data, image.filename, settings
        )
        job = _new_job(treatment)
        item = BatchItem(
            id=uuid.uuid4().hex,
            batch_id=batch.id,
            position=position,
            external_ref=image.external_ref,
            job_id=job.id,
            input_asset_id=input_id,
            input_thumbnail_id=thumb_id,
            created_at=now,
            updated_at=now,
        )
        generation = _new_run(item, treatment, job)
        if generation is not None:
            item.generation_id = generation.id
            generations[item.id] = generation
        items.append(item)
        jobs[job.id] = job

    def persist() -> None:
        for job in jobs.values():
            save_job(db, job)
        for generation in generations.values():
            insert_generation(db, generation)
        insert_batch(db, batch, items)

    await asyncio.to_thread(persist)
    # Snapshot before submitting: from then on the worker mutates jobs and items.
    response = _batch_response(batch, items, {k: dataclasses.replace(v) for k, v in jobs.items()})
    for item in items:
        await manager.submit(
            jobs[item.job_id],
            BatchItemWork(db, files, item, treatment, generations.get(item.id), provider),
        )
    return response


# ------------------------------------------------------------------ read


async def read_batch(db: Database, manager: JobManager, batch_id: str) -> BatchResponse:
    batch = await asyncio.to_thread(get_batch, db, batch_id)
    if batch is None:
        raise NotFoundError("Ese lote no existe.")
    items, jobs = await asyncio.to_thread(_load, db, [batch])
    return _batch_response(batch, items[batch.id], await _live_jobs(manager, jobs))


async def read_batches(db: Database, manager: JobManager, limit: int, offset: int) -> BatchPage:
    """Newest first."""
    page = await asyncio.to_thread(list_batches, db, limit, offset)
    items, jobs = await asyncio.to_thread(_load, db, page.items)
    jobs = await _live_jobs(manager, jobs)
    return BatchPage(
        items=[_batch_response(b, items[b.id], jobs) for b in page.items],
        total=page.total,
        limit=limit,
        offset=offset,
    )


# ---------------------------------------------------------------- cancel


async def cancel_batch(db: Database, manager: JobManager, batch_id: str) -> BatchResponse:
    """Queued images are cancelled now; the running one at its next checkpoint."""
    batch = await asyncio.to_thread(get_batch, db, batch_id)
    if batch is None:
        raise NotFoundError("Ese lote no existe.")
    items, jobs = await asyncio.to_thread(_load, db, [batch])
    for item in items[batch.id]:
        if not jobs[item.job_id].status.is_terminal:
            try:
                await manager.cancel(item.job_id)
            except AppError as error:  # it finished in the meantime
                if error.kind is not ErrorKind.CONFLICT:
                    raise
    return await read_batch(db, manager, batch_id)


# ----------------------------------------------------------------- rerun


def _replace_run(
    db: Database, files: FileStore, item: BatchItem, job: Job, generation: Generation | None
) -> None:
    """Points the item at a new run and deletes the previous one's job, generation and output.

    Sync, one transaction for the rows; the input is shared and stays.
    """
    old_job, old_generation = item.job_id, item.generation_id
    old_outputs = [a for a in (item.output_asset_id, item.output_thumbnail_id) if a]
    old_assets = list(get_assets(db, old_outputs).values())
    item.job_id = job.id
    item.generation_id = generation.id if generation else None
    item.output_asset_id = None
    item.output_thumbnail_id = None
    item.updated_at = utc_now()
    save_job(db, job)
    if generation is not None:
        insert_generation(db, generation)
    update_batch_item(db, item)
    with db.connect() as c:
        if old_generation:
            c.execute("DELETE FROM generations WHERE id = ?", (old_generation,))
        c.execute("DELETE FROM jobs WHERE id = ?", (old_job,))
        if old_outputs:
            placeholders = ",".join("?" for _ in old_outputs)
            c.execute(f"DELETE FROM assets WHERE id IN ({placeholders})", old_outputs)
    for asset in old_assets:
        files.delete(asset)


async def rerun_item(
    batch_id: str,
    item_id: str,
    override: TreatmentSchema | None,
    *,
    db: Database,
    files: FileStore,
    providers: ProviderRegistry,
    manager: JobManager,
) -> BatchItemResponse:
    """Runs one image again, with the batch's preset or with `override` for it only. The new
    result replaces the previous one."""
    batch = await asyncio.to_thread(get_batch, db, batch_id)
    item = await asyncio.to_thread(get_batch_item, db, batch_id, item_id)
    if batch is None or item is None:
        raise NotFoundError("Esa imagen del lote no existe.")
    current = await manager.get(item.job_id)
    if current is not None and not current.status.is_terminal:
        raise ConflictError("Esta imagen sigue en marcha; cancela el lote o espera.")

    replacement = override.to_domain() if override else None
    if replacement is not None and replacement.angle is None and replacement.effect is None:
        replacement = None  # an empty body means «again, with the preset»
    if replacement is not None:
        validate_treatment(replacement)
    item.override = replacement
    treatment = effective_treatment(batch, item)
    provider = _resolve_provider(providers, treatment)

    job = _new_job(treatment)
    generation = _new_run(item, treatment, job)
    await asyncio.to_thread(_replace_run, db, files, item, job, generation)
    response = _item_response(dataclasses.replace(item), dataclasses.replace(job))
    await manager.submit(job, BatchItemWork(db, files, item, treatment, generation, provider))
    return response


# ---------------------------------------------------------------- delete


def delete_batch(db: Database, files: FileStore, batch_id: str) -> int:
    """Deletes the batch with its jobs, generations and files. Sync. 409 while it runs."""
    batch = get_batch(db, batch_id)
    if batch is None:
        raise NotFoundError("Ese lote no existe.")
    items = list_batch_items(db, [batch_id])[batch_id]
    jobs = get_jobs(db, [item.job_id for item in items])
    if any(job.status not in TERMINAL_STATUSES for job in jobs.values()):
        raise ConflictError("El lote sigue en marcha; cancélalo o espera a que termine.")
    asset_ids = [
        asset_id
        for item in items
        for asset_id in (
            item.input_asset_id,
            item.input_thumbnail_id,
            item.output_asset_id,
            item.output_thumbnail_id,
        )
        if asset_id
    ]
    assets = list(get_assets(db, asset_ids).values())
    generation_ids = [item.generation_id for item in items if item.generation_id]
    job_ids = [item.job_id for item in items]
    with db.connect() as c:
        for table, column, ids in (
            ("generations", "id", generation_ids),
            ("batch_items", "batch_id", [batch_id]),
            ("jobs", "id", job_ids),
            ("assets", "id", asset_ids),
            ("batches", "id", [batch_id]),
        ):
            if ids:
                placeholders = ",".join("?" for _ in ids)
                c.execute(f"DELETE FROM {table} WHERE {column} IN ({placeholders})", ids)
    for asset in assets:
        files.delete(asset)
    return 1
