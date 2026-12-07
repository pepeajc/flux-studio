"""LoRA training service (phase 6): launch, follow and resume `mflux-train` runs.

A run trains a LoRA over an exported dataset with mflux's trainer in a SUBPROCESS
(app.services.training_runner): training peaks around 11.6 GB (benchmarks Fase A/B), an
allocation crash must not take the API down, and exiting the process frees every byte of
model memory. The recipe (config JSON) is stored verbatim in the run row; checkpoints are
resumable zips that mflux writes under the run's `checkpoints/` dir. Cancelling sends
SIGTERM, which makes the runner raise mflux's StopTrainingException: mflux saves a
checkpoint first, so a cancelled run is always resumable.

Every launch — new or resumed — re-exports the dataset first, so the layout on disk always
matches it. A resumed run gets a new run row but keeps writing checkpoints into the source
run's directory (the output path is baked into the checkpoint's config), and its adapter is
registered against the same base model and revision (plan §7).
"""

import asyncio
import contextlib
import json
import logging
import secrets
import shutil
import sys
import uuid
import zipfile
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path

from app.core.config import Settings
from app.core.errors import AppError, ConflictError, InvalidInputError, NotFoundError
from app.db.database import Database
from app.db.repositories import (
    bump_training_run_updated_at,
    delete_lora_adapter,
    delete_training_run,
    get_dataset,
    get_job,
    get_lora_adapter_by_run,
    get_training_run,
    insert_lora_adapter,
    insert_training_run,
    list_dataset_items,
    list_training_runs,
    save_job,
    utc_now,
)
from app.domain.datasets import DatasetMode
from app.domain.jobs import ErrorKind, Job, JobKind, JobStatus
from app.domain.training import (
    LORA_TARGETS,
    TRAINABLE_BASES,
    LoraAdapter,
    TrainableBase,
    TrainingRun,
    get_trainable_base,
)
from app.schemas.jobs import DeletionResult
from app.schemas.training import (
    TrainableBaseInfo,
    TrainingCreate,
    TrainingPage,
    TrainingResponse,
)
from app.services.datasets import EXPORT_SUBDIR, export_dataset
from app.services.inference.base import CancelCheck, Cancelled, ProviderError
from app.services.inference.mflux_engine import ml_available
from app.services.inference.registry import ProviderRegistry
from app.services.jobs.manager import JobManager
from app.services.jobs.work import WorkProgress
from app.services.storage.files import FileStore

logger = logging.getLogger(__name__)

RUNS_SUBDIR = "training_runs"
ADAPTERS_SUBDIR = "lora_adapters"
CHECKPOINTS_DIRNAME = "checkpoints"

# Memory policy of the verified benchmarks (docs/research/benchmarks/2026-12-06-lora-train-*.md):
# q8 + gradient checkpointing + low_ram + 2 GB cache peaked at ~11.6 GB with no swap at 512.
RECIPE_QUANTIZE = 8
RECIPE_LOW_RAM = True
RECIPE_GRADIENT_CHECKPOINTING = True
RECIPE_CACHE_LIMIT_GB = 2.0

UNEXPECTED_TRAINING_ERROR = "El entrenamiento falló por un error inesperado."

# Seconds a cancelling subprocess gets to write its checkpoint before being killed.
CANCEL_GRACE_SECONDS = 120.0

# How often the cancel watcher checks the flag while the subprocess runs.
_CANCEL_POLL_SECONDS = 0.25

_BACKEND_DIR = Path(__file__).resolve().parents[2]

# The runner subprocess: isolated so a crash or OOM never takes the API process down.
SubprocessSpawner = Callable[[list[str]], Awaitable[asyncio.subprocess.Process]]


async def _spawn_process(command: list[str]) -> asyncio.subprocess.Process:
    return await asyncio.create_subprocess_exec(
        *command,
        cwd=_BACKEND_DIR,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )


# Allocation failures look like this in MLX/Metal; anything else is a plain training error.
_MEMORY_MARKERS = ("memory", "allocat")


# --------------------------------------------------------------- trainable bases


def _base_model_dir(settings: Settings, base: TrainableBase) -> Path:
    """Local weights dir of a trainable base (the same dirs the engines use)."""
    if base.id == "flux2-klein-4b":
        return settings.klein_model_dir
    return settings.training_base_model_dir


def _base_installed(settings: Settings, base: TrainableBase) -> bool:
    return ml_available() and (_base_model_dir(settings, base) / base.weights_marker).is_file()


def read_trainable_bases(settings: Settings) -> list[TrainableBaseInfo]:
    """Sync (a couple of stat calls per base)."""
    return [
        TrainableBaseInfo(
            id=base.id,
            label=base.label,
            hf_repo=base.hf_repo,
            revision=base.revision,
            license=base.license,
            supports_edit=base.supports_edit,
            installed=_base_installed(settings, base),
        )
        for base in TRAINABLE_BASES
    ]


def get_trainable_base_or_fail(base_id: str) -> TrainableBase:
    base = get_trainable_base(base_id)
    if base is None:
        raise InvalidInputError("Ese modelo base no es entrenable.")
    return base


# --------------------------------------------------------------------- helpers


def _run_dir(files: FileStore, run_id: str) -> Path:
    path = (files.root / RUNS_SUBDIR / run_id).resolve()
    if not path.is_relative_to(files.root):
        raise ValueError(f"Run path outside storage: {run_id}")
    return path


def _export_path(files: FileStore, dataset_id: str) -> Path:
    return files.root / EXPORT_SUBDIR / dataset_id


def _checkpoint_output_path(config: dict[str, object]) -> Path:
    checkpoint = config.get("checkpoint")
    if not isinstance(checkpoint, dict) or "output_path" not in checkpoint:
        raise ValueError("Training config is missing its checkpoint.output_path")
    return Path(str(checkpoint["output_path"]))


def _checkpoint_dirs(files: FileStore, config_json: str) -> list[Path]:
    """The checkpoints dirs a run may write into. mflux appends a timestamp to the
    configured output_path on fresh runs, so the suffixed siblings are candidates too;
    a resumed run keeps writing into the source run's (timestamped) directory."""
    output = _checkpoint_output_path(json.loads(config_json))
    candidates = [output / CHECKPOINTS_DIRNAME]
    if output.parent.is_dir():
        for sibling in sorted(output.parent.glob(output.name + "_*")):
            candidates.append(sibling / CHECKPOINTS_DIRNAME)
    return [candidate for candidate in candidates if candidate.is_dir()]


def latest_checkpoint(files: FileStore, config_json: str) -> tuple[int, Path] | None:
    """The resumable checkpoint with the highest step number of a run. Sync."""
    best: tuple[int, Path] | None = None
    for checkpoints in _checkpoint_dirs(files, config_json):
        for entry in checkpoints.glob("*_checkpoint.zip"):
            stem = entry.name.split("_", 1)[0]
            if stem.isdigit():
                step = int(stem)
                if best is None or step > best[0]:
                    best = (step, entry)
    return best


def _build_config(
    settings: Settings,
    files: FileStore,
    base: TrainableBase,
    *,
    dataset_id: str,
    run_id: str,
    request: TrainingCreate,
    seed: int,
) -> dict[str, object]:
    """The mflux training config (keys verified against mflux 0.24.0's TrainingSpec)."""
    return {
        "model": base.mflux_model,
        "model_path": str(_base_model_dir(settings, base)),
        "data": str(_export_path(files, dataset_id)),
        "seed": seed,
        "steps": base.timestep_steps,
        "guidance": base.guidance,
        "quantize": RECIPE_QUANTIZE,
        "low_ram": RECIPE_LOW_RAM,
        "gradient_checkpointing": RECIPE_GRADIENT_CHECKPOINTING,
        "cache_limit_gb": RECIPE_CACHE_LIMIT_GB,
        "max_resolution": request.max_resolution,
        "training_loop": {"num_epochs": request.num_epochs, "batch_size": request.batch_size},
        "optimizer": {"name": "AdamW", "learning_rate": request.learning_rate},
        "checkpoint": {
            "output_path": str(_run_dir(files, run_id)),
            "save_frequency": request.save_frequency,
        },
        "lora_layers": {"targets": [dict(target, rank=request.rank) for target in LORA_TARGETS]},
    }


def _validate_dataset_for_training(
    db: Database, files: FileStore, settings: Settings, request: TrainingCreate
) -> TrainableBase:
    dataset = get_dataset(db, request.dataset_id)
    if dataset is None:
        raise NotFoundError("Ese dataset no existe.")
    if list_dataset_items(db, dataset.id, limit=1, offset=0).total == 0:
        raise InvalidInputError("El dataset está vacío; añade imágenes antes de entrenar.")
    base = get_trainable_base_or_fail(request.base_model)
    if dataset.mode is DatasetMode.EDIT and not base.supports_edit:
        raise InvalidInputError(
            f"{base.label} no admite entrenamiento de edición; usa FLUX.2 Klein Base 4B."
        )
    if not _base_installed(settings, base):
        raise AppError(
            ErrorKind.NOT_INSTALLED, f"Faltan los pesos de {base.label}.", status_code=409
        )
    # Rebuilds the mflux layout on disk (raises if the dataset has no usable items).
    export_dataset(db, files, dataset.id)
    return base


def _persist_run(
    db: Database,
    files: FileStore,
    run_id: str,
    base: TrainableBase,
    *,
    dataset_id: str,
    mode: DatasetMode,
    config: dict[str, object],
    now: datetime,
) -> tuple[Job, TrainingRun, Path]:
    """Writes the config file and the job + run rows. Returns them plus the config path."""
    job = Job(id=uuid.uuid4().hex, status=JobStatus.QUEUED, kind=JobKind.TRAINING, created_at=now)
    run_dir = _run_dir(files, run_id)
    run_dir.mkdir(parents=True, exist_ok=True)
    config_path = run_dir / "config.json"
    config_json = json.dumps(config, indent=2)
    config_path.write_text(config_json, encoding="utf-8")
    run = TrainingRun(
        id=run_id,
        job_id=job.id,
        dataset_id=dataset_id,
        mode=mode,
        base_model=base.id,
        base_revision=base.revision,
        config_json=config_json,
        created_at=now,
        updated_at=now,
    )
    save_job(db, job)
    insert_training_run(db, run)
    return job, run, config_path


# ---------------------------------------------------------------------- launch


async def create_training(
    db: Database,
    files: FileStore,
    settings: Settings,
    providers: ProviderRegistry,
    manager: JobManager,
    request: TrainingCreate,
) -> TrainingResponse:
    """Validates, exports the dataset and queues a training run. The endpoint awaits this."""
    base = await asyncio.to_thread(_validate_dataset_for_training, db, files, settings, request)
    dataset = await asyncio.to_thread(get_dataset, db, request.dataset_id)
    if dataset is None:  # raced with a delete between validation and here
        raise NotFoundError("Ese dataset no existe.")

    now = utc_now()
    seed = request.seed if request.seed is not None else secrets.randbelow(2**32)
    run_id = uuid.uuid4().hex
    config = _build_config(
        settings, files, base, dataset_id=dataset.id, run_id=run_id, request=request, seed=seed
    )
    job, run, config_path = await asyncio.to_thread(
        _persist_run,
        db,
        files,
        run_id,
        base,
        dataset_id=dataset.id,
        mode=dataset.mode,
        config=config,
        now=now,
    )
    response = TrainingResponse.from_domain(run, job, None, None)
    output_path = _checkpoint_output_path(config)
    await manager.submit(
        job,
        TrainingWork(
            db,
            files,
            providers,
            run_id=run.id,
            config_path=config_path,
            resume_path=None,
            checkpoints_dir=output_path / CHECKPOINTS_DIRNAME,
        ),
    )
    return response


# ----------------------------------------------------------------------- resume


def _validate_resume(db: Database, files: FileStore, run_id: str) -> tuple[TrainingRun, Path]:
    run = get_training_run(db, run_id)
    if run is None:
        raise NotFoundError("Ese entrenamiento no existe.")
    job = get_job(db, run.job_id)
    if job is not None and not job.status.is_terminal:
        raise ConflictError("Este entrenamiento está en marcha; no se puede reanudar.")
    checkpoint = latest_checkpoint(files, run.config_json)
    if checkpoint is None:
        raise InvalidInputError(
            "Este entrenamiento no tiene ningún checkpoint; llánzalo de nuevo desde cero."
        )
    return run, checkpoint[1]


async def resume_training(
    db: Database,
    files: FileStore,
    settings: Settings,
    providers: ProviderRegistry,
    manager: JobManager,
    run_id: str,
) -> TrainingResponse:
    """Continues a finished run from its latest checkpoint as a new run (same recipe)."""
    source, checkpoint_path = await asyncio.to_thread(_validate_resume, db, files, run_id)
    base = get_trainable_base_or_fail(source.base_model)
    if not _base_installed(settings, base):
        raise AppError(
            ErrorKind.NOT_INSTALLED, f"Faltan los pesos de {base.label}.", status_code=409
        )
    dataset = await asyncio.to_thread(get_dataset, db, source.dataset_id)
    if dataset is None:  # defensive: deletes refuse while runs reference them
        raise NotFoundError("El dataset de este entrenamiento no existe.")
    # Same deterministic export dir; refreshed so a dataset edited since then is honoured.
    await asyncio.to_thread(export_dataset, db, files, dataset.id)

    now = utc_now()
    config = json.loads(source.config_json)  # the checkpoint's recipe, verbatim
    new_run_id = uuid.uuid4().hex
    job, run, config_path = await asyncio.to_thread(
        _persist_run,
        db,
        files,
        new_run_id,
        base,
        dataset_id=dataset.id,
        mode=source.mode,
        config=config,
        now=now,
    )
    response = TrainingResponse.from_domain(run, job, None, None)
    await manager.submit(
        job,
        TrainingWork(
            db,
            files,
            providers,
            run_id=run.id,
            config_path=config_path,
            resume_path=checkpoint_path,
            checkpoints_dir=checkpoint_path.parent,
        ),
    )
    return response


# ------------------------------------------------------------------- read/delete


def read_trainings(db: Database, files: FileStore, limit: int, offset: int) -> TrainingPage:
    """Sync. Newest first, each with its job, adapter and latest checkpoint step."""
    page = list_training_runs(db, limit=limit, offset=offset)
    items = []
    for run, job in page.items:
        adapter = get_lora_adapter_by_run(db, run.id)
        checkpoint = latest_checkpoint(files, run.config_json)
        items.append(
            TrainingResponse.from_domain(run, job, adapter, checkpoint[0] if checkpoint else None)
        )
    return TrainingPage(items=items, total=page.total, limit=limit, offset=offset)


def read_training(db: Database, files: FileStore, run_id: str) -> TrainingResponse:
    """Sync. Uses the stored job; live progress comes from the job endpoints."""
    run = get_training_run(db, run_id)
    if run is None:
        raise NotFoundError("Ese entrenamiento no existe.")
    job = get_job(db, run.job_id)
    if job is None:
        raise NotFoundError("Ese entrenamiento no tiene trabajo asociado.")
    adapter = get_lora_adapter_by_run(db, run.id)
    checkpoint = latest_checkpoint(files, run.config_json)
    return TrainingResponse.from_domain(run, job, adapter, checkpoint[0] if checkpoint else None)


def delete_training(db: Database, files: FileStore, run_id: str) -> DeletionResult:
    """Deletes one run with its adapter file, config and checkpoints. Sync.

    409 while the run's job is unfinished. A resumed run shares checkpoints with its source
    run's directory: deleting the source also removes those checkpoints (documented edge).
    """
    run = get_training_run(db, run_id)
    if run is None:
        raise NotFoundError("Ese entrenamiento no existe.")
    job = get_job(db, run.job_id)
    if job is not None and not job.status.is_terminal:
        raise ConflictError("Este entrenamiento está en marcha; cancéralo o espera a que termine.")
    adapter = delete_lora_adapter(db, run.id)
    if adapter is not None:
        files.delete_path(adapter.rel_path)
    shutil.rmtree(_run_dir(files, run.id), ignore_errors=True)
    # Fresh runs get a `<run_id>_YYYYMMDD_HHMMSS` sibling with the checkpoints inside.
    for sibling in (files.root / RUNS_SUBDIR).glob(f"{run.id}_*"):
        if sibling.is_relative_to(files.root):
            shutil.rmtree(sibling, ignore_errors=True)
    delete_training_run(db, run.id)
    return DeletionResult(deleted=1)


# ------------------------------------------------------------------ the work


def _parse_line(raw: bytes) -> dict[str, object] | None:
    """One protocol line of the runner's stdout; anything else is ignored."""
    line = raw.decode(encoding="utf-8", errors="replace").strip()
    if not line:
        return None
    try:
        payload = json.loads(line)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _as_int(value: object) -> int:
    """A protocol field that must be an integer (progress steps, checkpoint step)."""
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    raise ValueError(f"Expected an integer, got {type(value).__name__}")


def _is_memory_failure_text(text: str) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in _MEMORY_MARKERS)


def _failure_from(return_code: int, stderr: bytes, outcome: dict[str, object] | None) -> Exception:
    """Maps a failed subprocess to a ProviderError the UI can explain."""
    if outcome is not None and outcome.get("type") == "error":
        kind = {
            "out_of_memory": ErrorKind.OUT_OF_MEMORY,
            "invalid_input": ErrorKind.INVALID_INPUT,
        }.get(str(outcome.get("kind")), ErrorKind.INFERENCE)
        message = {
            ErrorKind.OUT_OF_MEMORY: "No hubo memoria suficiente para entrenar el adaptador.",
            ErrorKind.INVALID_INPUT: "La configuración del entrenamiento no es válida.",
            ErrorKind.INFERENCE: UNEXPECTED_TRAINING_ERROR,
        }[kind]
        return ProviderError(kind, message)
    tail = stderr.decode(encoding="utf-8", errors="replace")[-4000:]
    logger.error("Training run failed (exit %s). stderr tail: %s", return_code, tail)
    if _is_memory_failure_text(tail):
        return ProviderError(
            ErrorKind.OUT_OF_MEMORY, "No hubo memoria suficiente para entrenar el adaptador."
        )
    return ProviderError(ErrorKind.INFERENCE, UNEXPECTED_TRAINING_ERROR)


class TrainingWork:
    """One training run in its subprocess: stream progress, cancel via SIGTERM, register
    the adapter when mflux finishes. Runs in the job worker (async)."""

    failure_message = UNEXPECTED_TRAINING_ERROR

    def __init__(
        self,
        db: Database,
        files: FileStore,
        providers: ProviderRegistry,
        *,
        run_id: str,
        config_path: Path,
        resume_path: Path | None,
        checkpoints_dir: Path,
        spawner: SubprocessSpawner | None = None,
    ) -> None:
        self._db = db
        self._files = files
        self._providers = providers
        self._run_id = run_id
        self._config_path = config_path
        self._resume_path = resume_path
        self._checkpoints_dir = checkpoints_dir
        self._spawner = spawner

    async def run(self, progress: WorkProgress, is_cancelled: CancelCheck, job: Job) -> None:
        del job  # the manager owns the job state; progress goes through the reporter
        # Training needs the unified memory the resident engine is holding: free it first.
        await self._providers.release_resident()
        await progress.loading_model()

        run = await asyncio.to_thread(get_training_run, self._db, self._run_id)
        if run is None:
            raise ProviderError(ErrorKind.INVALID_INPUT, "Este entrenamiento ya no existe.")
        if get_trainable_base(run.base_model) is None:
            raise ProviderError(
                ErrorKind.INVALID_INPUT,
                "El modelo base de este entrenamiento ya no está disponible.",
            )

        command = [sys.executable, "-m", "app.services.training_runner"]
        if self._resume_path is not None:
            command += ["--resume", str(self._resume_path)]
        else:
            command += ["--config", str(self._config_path)]

        spawner = self._spawner if self._spawner is not None else _spawn_process
        process = await spawner(command)
        stderr_task: asyncio.Task[bytes] | None = None
        if process.stderr is not None:
            stderr_task = asyncio.create_task(process.stderr.read())

        outcome: dict[str, object] | None = None
        cancel_requested = False

        async def watch_cancellation() -> None:
            """Terminates the process even if it stops emitting lines (a hung load, a long
            mflux phase without progress): the runner then saves its checkpoint."""
            nonlocal cancel_requested
            while not is_cancelled():
                await asyncio.sleep(_CANCEL_POLL_SECONDS)
            cancel_requested = True
            with contextlib.suppress(ProcessLookupError):
                if not getattr(process, "terminated", False):
                    process.terminate()

        watcher = asyncio.create_task(watch_cancellation())
        try:
            assert process.stdout is not None
            async for raw in process.stdout:
                payload = _parse_line(raw)
                if payload is None:
                    continue
                kind = str(payload.get("type"))
                if kind == "progress" and not cancel_requested:
                    if is_cancelled():
                        cancel_requested = True
                        # The runner saves a resumable checkpoint before exiting.
                        process.terminate()
                    else:
                        await progress.step(_as_int(payload["step"]), _as_int(payload["total"]))
                elif kind in ("done", "cancelled", "error"):
                    outcome = payload
            cancelling = cancel_requested or is_cancelled()
            return_code = await asyncio.wait_for(
                process.wait(), timeout=CANCEL_GRACE_SECONDS if cancelling else None
            )
        except TimeoutError:
            # The checkpoint save overran the grace period: nothing more to wait for.
            process.kill()
            await process.wait()
            raise Cancelled from None
        finally:
            watcher.cancel()
            stderr = await stderr_task if stderr_task is not None else b""

        if cancel_requested or is_cancelled():
            raise Cancelled
        if outcome is not None and outcome.get("type") == "cancelled":
            # Stopped by a signal from outside the app; the checkpoint is still saved.
            raise Cancelled
        if outcome is not None and outcome.get("type") == "done" and return_code == 0:
            checkpoint_path = Path(str(outcome["checkpoint"]))
            step = _as_int(outcome["step"])
            await progress.saving()
            await asyncio.to_thread(self._register_adapter, run, checkpoint_path, step)
            return
        raise _failure_from(return_code, stderr, outcome)

    def _register_adapter(self, run: TrainingRun, checkpoint_path: Path, step: int) -> None:
        """Sync: extracts the adapter safetensors from the final checkpoint and registers it."""
        member = f"{step:07d}_adapter.safetensors"
        with zipfile.ZipFile(checkpoint_path) as bundle:
            data = bundle.read(member)
        rel_path = f"{ADAPTERS_SUBDIR}/{run.id}/{member}"
        destination = (self._files.root / rel_path).resolve()
        if not destination.is_relative_to(self._files.root):
            raise ValueError(f"Adapter path outside storage: {rel_path}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
        base = get_trainable_base(run.base_model)
        config = json.loads(run.config_json)
        adapter = LoraAdapter(
            id=uuid.uuid4().hex,
            run_id=run.id,
            base_model=run.base_model,
            base_revision=run.base_revision,
            mode=run.mode,
            rank=int(config["lora_layers"]["targets"][0]["rank"]),
            rel_path=rel_path,
            size_bytes=len(data),
            license=base.license if base is not None else "unknown",
            created_at=utc_now(),
        )
        insert_lora_adapter(self._db, adapter)
        bump_training_run_updated_at(self._db, run.id)
        logger.info("Training run %s registered adapter %s (step %d)", run.id, member, step)
