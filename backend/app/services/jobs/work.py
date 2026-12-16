"""Units of work the job queue can run (plan §3: one heavy job at a time).

The JobManager owns the queue, the live state and the SSE fan-out; a `JobWork` owns what one
job does. Two kinds exist today: `GenerationWork` (one edit through an engine) and
`TrainingWork` (one `mflux-train` subprocess, in app.services.training).
"""

import asyncio
import secrets
from typing import Protocol

from app.db.database import Database
from app.db.repositories import get_asset, save_generation_outcome
from app.domain.jobs import AssetKind, ErrorKind, Generation, Job
from app.services.effects.apply import apply_effect
from app.services.inference.base import (
    CancelCheck,
    Cancelled,
    EditProvider,
    EditRequest,
    EditResult,
    LoraSpec,
    ProgressReporter,
    ProviderError,
)
from app.services.storage.files import FileStore, safe_stem
from app.services.storage.images import make_thumbnail, resize_for_work

MAX_SEED = 2**32 - 1
UNEXPECTED_GENERATION_ERROR = "La edición falló por un error inesperado."


class WorkProgress(ProgressReporter, Protocol):
    """What the manager's reporter offers to works (providers only need the base)."""

    async def preparing(self) -> None: ...

    async def saving(self) -> None: ...


class JobWork(Protocol):
    """What the worker runs for one job. Raises Cancelled or ProviderError itself."""

    # Message used when the work crashes outside its normal error paths.
    failure_message: str

    async def run(self, progress: WorkProgress, is_cancelled: CancelCheck, job: Job) -> None: ...


class GenerationWork:
    """One edit: resolves the input, calls the provider and stores the output."""

    failure_message = UNEXPECTED_GENERATION_ERROR

    def __init__(
        self,
        db: Database,
        files: FileStore,
        generation: Generation,
        provider: EditProvider,
        lora: LoraSpec | None = None,
        max_input_side: int | None = None,
    ) -> None:
        self._db = db
        self._files = files
        self._generation = generation
        self._provider = provider
        self._lora = lora
        self._max_input_side = max_input_side

    async def run(self, progress: WorkProgress, is_cancelled: CancelCheck, job: Job) -> None:
        generation = self._generation
        generation.engine_id = self._provider.id
        generation.engine_name = self._provider.name
        generation.simulated = self._provider.simulated
        # Record the engine up front so a failed edit still says which engine failed.
        await asyncio.to_thread(save_generation_outcome, self._db, generation)
        await progress.preparing()
        input_asset = await asyncio.to_thread(get_asset, self._db, generation.input_asset_id)
        if input_asset is None:
            raise ProviderError(ErrorKind.INVALID_INPUT, "No se encontró la imagen de entrada.")
        image = await asyncio.to_thread(self._files.resolve(input_asset).read_bytes)
        if is_cancelled():
            raise Cancelled

        # The original asset stays as uploaded; the engine gets a smaller working copy so a huge
        # photo does not turn into minutes of inference (ADR 0014).
        if self._max_input_side is not None:
            image, _, _ = await asyncio.to_thread(resize_for_work, image, self._max_input_side)

        seed = generation.parameters.seed
        if seed is None:
            seed = secrets.randbelow(MAX_SEED + 1)
        request = EditRequest(
            image=image,
            prompt=generation.prompt,
            parameters=generation.parameters,
            seed=seed,
            lora=self._lora,
            angle=generation.angle,
        )
        started = asyncio.get_running_loop().time()
        result = await self._provider.edit(request, progress, is_cancelled)
        duration_ms = round((asyncio.get_running_loop().time() - started) * 1000)

        if generation.effect is not None:
            # Same pipeline for every engine: the effect is applied to what the engine returned.
            if is_cancelled():
                raise Cancelled
            png = await asyncio.to_thread(apply_effect, result.image_png, generation.effect)
            result = EditResult(image_png=png, width=result.width, height=result.height)

        await progress.saving()
        await asyncio.to_thread(
            self._save_output, input_asset.filename, result, generation, seed, duration_ms
        )

    def _save_output(
        self,
        filename: str,
        result: EditResult,
        generation: Generation,
        seed: int,
        duration_ms: int,
    ) -> None:
        """Sync: writes the output image and its thumbnail, then the generation outcome."""
        stem = safe_stem(filename)
        output = self._files.save(
            result.image_png,
            kind=AssetKind.OUTPUT,
            extension="png",
            width=result.width,
            height=result.height,
            filename=f"{stem}-editada.png",
        )
        thumb_bytes, tw, th = make_thumbnail(result.image_png)
        thumb = self._files.save(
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
        save_generation_outcome(self._db, generation)
